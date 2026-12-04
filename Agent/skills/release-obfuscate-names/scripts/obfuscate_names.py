#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
obfuscate_names.py —— Python 项目“去语义化”重命名工具

默认行为：先把项目完整复制到同级目录 <项目名>_obfuscated，所有改写与改名只
发生在副本上，原目录完全不动。加 --in-place 可切换为原地修改。

功能：
  1. 将项目内的目录、脚本文件重命名为无语义随机名（__init__.py 保留原名）；
  2. 同步改写 Python 脚本中的引用：
       - import a.b / import a.b as x
       - from a.b import c（含相对导入 from . / from ..、括号换行、别名）
       - from a import b（b 本身是子模块时一并改名）
       - 代码正文中对已导入模块的引用（属性链 a.b.c()、裸名使用）
       - __import__("a.b") / importlib.import_module("a.b")
       - 与已知模块路径完全匹配的“点分字符串”（如 settings 里的 "core.engine"）
  3. 同步改写“路径字符串”中对被改名目录/文件的引用（默认开启）：
       - os.path.join(BASE, 'model', 'infer_weights', 'x.pth')
       - Path(BASE) / 'model' / 'infer_weights'
       - open('model/infer_weights/x.pth')、glob.glob('model/*.pth')
       - f-string 中的路径片段，如 f'model/{name}.pth'
     同名目录/文件的歧义按两级策略自动消除：
       a) 多段路径按“完整相对路径后缀”精确匹配（'a/utils' 只命中 a/utils）；
       b) 单段路径参考“引用语句所在文件的目录”消歧（a/foo.py 里的 'utils'
          优先解释为 a/utils）；仍无法唯一确定的，跳过并逐条警告。
  4. 输出新旧名称映射 JSON，便于回滚与运维对照。

用法：
  python3 obfuscate_names.py --project /path/to/project [选项]

常用选项：
  --dry-run              只打印将要发生的变化，不复制、不修改
  --copy-to DIR          指定副本输出目录（默认 <项目名>_obfuscated，已存在则加序号）
  --in-place             不复制，直接在原目录上修改（危险，先备份）
  --keep main.py wsgi.py 保留不改名的文件/目录名（建议保留入口脚本）
  --keep-paths PATH ...  保留指定相对路径和它的父目录。目录内的名称也会保留。
  --no-path-strings      关闭“路径字符串”替换（第 3 项功能）
  --exts .sh .bash       除 .py 外需要一并改名的扩展名（不改写其内部引用）
  --scan-text .ini .yaml .conf .toml .cfg
                         在这些文本文件中同步替换“点分模块路径”字面量
  --exclude tests docs   额外排除的目录名
  --seed 12345           随机种子，便于复现同一套命名
  --aggressive-strings   连“无点的单字符串”也尝试按模块名替换（慎用）
  --map-out PATH         映射 JSON 输出路径（默认：副本同级 <名称>_name_mapping.json）

注意：
  * 复制副本时会跳过 venv/.git/__pycache__ 等目录（见 EXCLUDE_DIRS_DEFAULT）。
  * 项目外部对旧名字的引用（systemd unit、Dockerfile CMD、crontab、nginx、
    supervisor 等）脚本无法感知，需按映射 JSON 手工调整。
  * 动态拼接的导入/路径（如 "plugins." + name、'mo' + 'del'）无法静态识别。
  * 按“引用文件位置”消歧等价于假设路径基于 os.path.dirname(__file__)；若实际
    基于项目根目录（BASE_DIR）且文件不在根目录，可能选错候选，请用 --dry-run
    核对输出中的路径替换。
  * 若代码把模块名赋值给同名变量（shadowing），正文改写可能误判。
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import random
import re
import shutil
import string
import sys
import time
from pathlib import Path

EXCLUDE_DIRS_DEFAULT = {
    ".git", ".hg", ".svn", "__pycache__", ".idea", ".vscode",
    "venv", ".venv", "env", "node_modules",
    ".tox", ".nox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build",
}
ALWAYS_KEEP_FILES = {"__init__.py"}   # 包标识，改名会破坏包结构
IDENT = r"[A-Za-z_]\w*"
DOTTED_RE = re.compile(rf"{IDENT}(?:\.{IDENT})*")

# 视为“路径语境”的函数/构造器：其字符串参数允许做路径替换
PATH_FUNCS = {
    "join", "Path", "PurePath", "PurePosixPath", "PureWindowsPath",
    "open", "makedirs", "mkdir", "listdir", "scandir", "walk",
    "exists", "isdir", "isfile", "islink", "lexists",
    "remove", "unlink", "rmdir", "removedirs", "rename", "replace",
    "copy", "copy2", "copytree", "move",
    "glob", "iglob", "abspath", "expanduser", "realpath", "relpath",
    "split", "splitext", "basename", "dirname", "normpath",
}
_SPECIAL_SEGS = {"", ".", ".."}


# ----------------------------------------------------------------------
# 随机命名
# ----------------------------------------------------------------------
def name_generator(seed=None):
    rng = random.Random(seed)
    used = set()

    def gen() -> str:
        while True:
            name = rng.choice(string.ascii_lowercase) + "".join(
                rng.choices(string.ascii_lowercase + string.digits, k=7)
            )
            if name not in used:
                used.add(name)
                return name

    return gen


# ----------------------------------------------------------------------
# 扫描项目
# ----------------------------------------------------------------------
def project_relative_path(value: str) -> Path:
    path: Path = Path(value.replace("\\", "/"))
    if not path.parts or path.anchor or ".." in path.parts or re.match(r"^[A-Za-z]:", value):
        raise argparse.ArgumentTypeError(f"应使用项目内的相对路径：{value}")
    return path


def scan_project(root: Path, exclude_dirs, keep_names, script_exts, keep_paths: set[Path]):
    rename_dirs, rename_files, py_files = [], [], []
    keep_ancestors: set[Path] = {parent for path in keep_paths for parent in path.parents}
    fixed_paths: set[Path] = set()
    for cur, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in exclude_dirs and not d.endswith(".egg-info")
        )
        rel_dir = Path(cur).relative_to(root)
        in_kept_tree: bool = not keep_paths.isdisjoint((rel_dir, *rel_dir.parents))
        for d in dirnames:
            directory: Path = rel_dir / d
            if in_kept_tree or directory in keep_paths or directory in keep_ancestors:
                fixed_paths.add(directory)
            elif d not in keep_names and not d.startswith("."):
                rename_dirs.append(directory)
        for f in sorted(filenames):
            rel = rel_dir / f
            suf = Path(f).suffix.lower()
            if suf == ".py":
                py_files.append(rel)
            if in_kept_tree or rel in keep_paths:
                fixed_paths.add(rel)
            elif (suf in script_exts and f not in keep_names
                  and f not in ALWAYS_KEEP_FILES and not f.startswith(".")):
                rename_files.append(rel)
    return rename_dirs, rename_files, py_files, fixed_paths


# ----------------------------------------------------------------------
# 构建映射
# ----------------------------------------------------------------------
def build_path_maps(dirs, files, gen):
    dir_map = {}
    for rel in sorted(dirs, key=lambda p: len(p.parts)):           # 先父后子
        parent_new = dir_map.get(rel.parent.as_posix(), rel.parent.as_posix())
        dir_map[rel.as_posix()] = (Path(parent_new) / gen()).as_posix()
    file_map = {}
    for rel in files:
        parent_new = dir_map.get(rel.parent.as_posix(), rel.parent.as_posix())
        file_map[rel.as_posix()] = (Path(parent_new) / (gen() + rel.suffix)).as_posix()
    return dir_map, file_map


def dotted_of(rel: Path, is_file: bool) -> str:
    parts = list(rel.parts)
    if is_file:
        parts[-1] = Path(parts[-1]).stem
        if parts[-1] == "__init__":
            parts = parts[:-1]
    return ".".join(parts)


class NameMapper:
    """old dotted path -> new dotted path，支持 src-layout 的后缀匹配。"""

    def __init__(self, module_map):
        self.map = module_map
        self.index = {}
        for full in module_map:
            parts = full.split(".")
            for i in range(len(parts)):
                self.index.setdefault(".".join(parts[i:]), set()).add(full)

    def resolve(self, dotted_name: str):
        if dotted_name in self.map:
            return dotted_name
        hit = self.index.get(dotted_name)
        if hit and len(hit) == 1:
            return next(iter(hit))
        return None

    def map_dotted(self, dotted_name: str):
        """最长前缀匹配：a.b.c 中 a.b 是已知模块 -> 新前缀 + .c；否则返回 None。
        对 src 布局做后缀匹配时，新名字保持与查询相同的组件数（不含 src 前缀）。"""
        if not dotted_name or not DOTTED_RE.fullmatch(dotted_name):
            return None
        parts = dotted_name.split(".")
        for i in range(len(parts), 0, -1):
            full = self.resolve(".".join(parts[:i]))
            if full:
                new_comps = self.map[full].split(".")
                new_prefix = ".".join(new_comps[len(new_comps) - i:])
                rest = parts[i:]
                return ".".join([new_prefix, *rest]) if rest else new_prefix
        return None


class PathMapper:
    """旧相对路径（posix）-> 新相对路径；按“后缀片段序列”匹配并消歧。

    index: 片段元组（某条旧相对路径的任意后缀）-> 命中该后缀的全部旧路径。
    例：a/utils、model/infer_weights 会注册 ("utils",)、("a","utils")、
        ("infer_weights",)、("model","infer_weights") 等 key。
    """

    def __init__(self, rel_map):
        self.map = rel_map
        self.index = {}
        for old in rel_map:
            parts = old.split("/")
            for i in range(len(parts)):
                self.index.setdefault(tuple(parts[i:]), set()).add(old)

    def resolve_run(self, key, file_dir):
        """key 为连续片段序列。返回 (命中的旧相对路径 或 None, 是否歧义)。"""
        cands = self.index.get(tuple(key))
        if not cands:
            return None, False
        if len(cands) == 1:
            return next(iter(cands)), False
        # 消歧：假设路径相对于“引用文件所在目录”
        guess = "/".join([*file_dir, *key])
        if guess in cands:
            return guess, False
        return None, True

    def map_string(self, value, file_dir):
        """多段路径字符串：贪心最长匹配逐段替换。
        返回 (新字符串 或 None, 歧义描述列表)。"""
        if "://" in value:
            return None, []
        sep = "\\" if ("\\" in value and "/" not in value) else "/"
        parts = value.split(sep)
        amb, changed, i = [], False, 0
        while i < len(parts):
            if parts[i] in _SPECIAL_SEGS:
                i += 1
                continue
            hit = False
            for j in range(len(parts), i, -1):
                window = parts[i:j]
                if any(seg in _SPECIAL_SEGS for seg in window):
                    continue
                full, is_amb = self.resolve_run(window, file_dir)
                if full:
                    replacement = self.map[full].split("/")[-(j - i):]
                    if replacement != window:
                        parts[i:j] = replacement
                        changed = True
                    i = j
                    hit = True
                    break
                if is_amb:
                    # 片段越短候选只会越多（单调），不必再试更短窗口；
                    # hit 保持 False，让外层 i += 1 正常前进，否则死循环
                    amb.append("/".join(window))
                    break
            if not hit:
                i += 1
        return (sep.join(parts) if changed else None), amb

    def map_bare(self, left_segs, file_dir):
        """单段替换（路径语境中的裸字符串）。left_segs 是以当前段结尾的
        连续片段（含左侧兄弟参数），取最长后缀匹配。
        返回 (当前段的新值 或 None, 歧义描述 或 None)。"""
        for size in range(len(left_segs), 0, -1):
            key = left_segs[-size:]
            full, is_amb = self.resolve_run(key, file_dir)
            if full:
                return self.map[full].split("/")[-1], None
            if is_amb:
                return None, "/".join(key)
        return None, None


# ----------------------------------------------------------------------
# Python 源码改写（基于 AST 定位 + 原位替换，保留格式）
# ----------------------------------------------------------------------
def _line_starts(data: bytes):
    starts = [0]
    for i, b in enumerate(data):
        if b == 0x0A:
            starts.append(i + 1)
    return starts


def _replace_string_literal(seg: str, new_value: str) -> str:
    """替换字符串字面量的内容，保留引号与 r/f/b 前缀。"""
    m = re.search(r"[\"']", seg)
    if not m:
        return new_value      # f-string 内部片段本身没有引号，直接替换
    i = m.start()
    q = seg[i]
    j = seg.rfind(q)
    if j <= i:
        return seg
    return seg[: i + 1] + new_value + seg[j:]


def _is_dynamic_import_call(node) -> bool:
    if not isinstance(node, ast.Call) or not node.args:
        return False
    f = node.func
    if isinstance(f, ast.Name) and f.id == "__import__":
        return True
    if isinstance(f, ast.Attribute) and f.attr in {"import_module", "find_spec"}:
        return True
    return False


def _in_path_context(node, parent) -> bool:
    """字符串是否处于“路径语境”：os.path.join/Path/open 等参数，或 Path / 除法链。"""
    p = parent.get(node)
    if isinstance(p, ast.BinOp) and isinstance(p.op, ast.Div) and p.right is node:
        return True
    if isinstance(p, ast.Call) and node in p.args:
        f = p.func
        name = f.attr if isinstance(f, ast.Attribute) else (
            f.id if isinstance(f, ast.Name) else None)
        if name in PATH_FUNCS:
            return True
    return False


def _gather_left_segments(node, parent):
    """收集当前字符串左侧的连续兄弟字符串片段（含自身），用于多段消歧。
    覆盖 os.path.join(BASE, 'a', 'utils') 与 Path(BASE) / 'a' / 'utils'。"""
    p = parent.get(node)
    if isinstance(p, ast.BinOp) and isinstance(p.op, ast.Div) and p.right is node:
        segs = []
        cur = p
        while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div) \
                and isinstance(cur.right, ast.Constant) \
                and isinstance(cur.right.value, str):
            segs.insert(0, cur.right.value)
            cur = cur.left
        return segs or [node.value]
    if isinstance(p, ast.Call) and node in p.args:
        idx = p.args.index(node)
        segs = [node.value]
        for a in reversed(p.args[:idx]):
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                segs.insert(0, a.value)
            else:
                break
        return segs
    return [node.value]


def _from_target(node: ast.ImportFrom, pkg_ctx):
    """计算 from-import 目标的绝对点分路径，失败返回 None。"""
    level = node.level or 0
    if level == 0:
        return node.module or ""
    cut = level - 1
    if cut > len(pkg_ctx):
        return None
    base = pkg_ctx[: len(pkg_ctx) - cut]
    return ".".join([*base, node.module] if node.module else base)


def _rewrite_from_segment(seg: str, node: ast.ImportFrom, mapper: NameMapper, pkg_ctx):
    level = node.level or 0
    target = _from_target(node, pkg_ctx)
    if not target:
        return None

    mapped_target = mapper.map_dotted(target)

    # 生成 from 后面应写的新模块文本
    new_module_txt = None
    if mapped_target is not None:
        if level == 0:
            new_module_txt = mapped_target
        else:
            base = pkg_ctx[: len(pkg_ctx) - (level - 1)]
            base_txt = ".".join(base)
            mapped_base = mapper.map_dotted(base_txt) if base_txt else ""
            if mapped_base is None:
                mapped_base = base_txt
            if mapped_base and mapped_target.startswith(mapped_base + "."):
                new_module_txt = mapped_target[len(mapped_base) + 1:]
            elif mapped_target == mapped_base:
                new_module_txt = ""
            else:
                new_module_txt = mapped_target   # 兜底

    m = re.search(r"\bimport\b", seg)
    if not m:
        return None
    head, tail = seg[: m.end()], seg[m.end():]

    if new_module_txt is not None:
        old_mod_txt = ("." * level + (node.module or "")) if level else node.module
        repl = ("." * level + new_module_txt) if level else new_module_txt
        head = re.sub(
            r"(\bfrom\s+)" + re.escape(old_mod_txt) + r"(?=\s*import)",
            lambda mm: mm.group(1) + repl,
            head, count=1,
        )

    # from X import name —— name 本身是子模块时同步改名
    for alias in node.names:
        if alias.name == "*":
            continue
        full = mapper.resolve(f"{target}.{alias.name}")
        if full:
            new_last = mapper.map[full].split(".")[-1]
            if new_last != alias.name:
                tail = re.sub(
                    rf"(?<![\w.]){re.escape(alias.name)}(?![\w.])",
                    lambda _m, r=new_last: r, tail, count=1,
                )
    return head + tail


def rewrite_py_source(src: str, mapper: NameMapper, pkg_ctx,
                      path_mapper=None, aggressive=False):
    """返回 (新源码, 警告列表)。"""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return src, [f"语法错误({e})，已跳过内容改写（文件仍会改名，需人工检查引用）"]

    data = src.encode("utf-8")
    starts = _line_starts(data)

    def off(node, end=False):
        if end:
            return starts[node.end_lineno - 1] + node.end_col_offset
        return starts[node.lineno - 1] + node.col_offset

    parent = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parent[c] = n

    # ---- 第一遍：收集“绑定到被改名模块”的局部名，及 import 语句的文本区间 ----
    bound = {}          # local_name -> (old_module_dotted, asname 或 None)
    import_spans = []   # import 语句的字节区间（其中的 Name 不再单独改写）

    def bind(local, full, asname):
        if full and local:
            bound[local] = (full, asname)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            import_spans.append((off(node), off(node, True)))
            for alias in node.names:
                if alias.asname:
                    full = mapper.resolve(alias.name)
                    if full:
                        bind(alias.asname, full, alias.asname)
                else:
                    root_name = alias.name.split(".")[0]
                    full = mapper.resolve(root_name)
                    if full:
                        bind(root_name, full, None)
        elif isinstance(node, ast.ImportFrom):
            import_spans.append((off(node), off(node, True)))
            target = _from_target(node, pkg_ctx)
            if not target:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                full = mapper.resolve(f"{target}.{alias.name}")
                if full:
                    bind(alias.asname or alias.name, full, alias.asname)

    def new_local(local):
        full_old, asn = bound[local]
        if asn:
            return asn
        return mapper.map[full_old].split(".")[-1]

    def in_import_span(node):
        s, e = off(node), off(node, True)
        return any(s >= a and e <= b for a, b in import_spans)

    edits = []   # (start, end, new_bytes)，互不重迭
    warnings = []

    # ---- 第二遍：改写 ----
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            seg = ast.get_source_segment(src, node)
            if seg is None:
                continue
            new_seg = seg
            for alias in node.names:
                mapped = mapper.map_dotted(alias.name)
                if mapped and mapped != alias.name:
                    new_seg = re.sub(
                        rf"(?<![\w.]){re.escape(alias.name)}(?![\w.])",
                        lambda _m, r=mapped: r, new_seg, count=1,
                    )
            if new_seg != seg:
                edits.append((off(node), off(node, True), new_seg.encode("utf-8")))

        elif isinstance(node, ast.ImportFrom):
            seg = ast.get_source_segment(src, node)
            if seg is None:
                continue
            new_seg = _rewrite_from_segment(seg, node, mapper, pkg_ctx)
            if new_seg and new_seg != seg:
                edits.append((off(node), off(node, True), new_seg.encode("utf-8")))

        elif _is_dynamic_import_call(node):
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                    and "." not in arg.value:          # 无点的单模块名
                mapped = mapper.map_dotted(arg.value)
                if mapped and mapped != arg.value:
                    seg = ast.get_source_segment(src, arg)
                    if seg:
                        new_seg = _replace_string_literal(seg, mapped)
                        edits.append((off(arg), off(arg, True), new_seg.encode("utf-8")))

        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            statement = parent.get(node)
            if isinstance(statement, ast.Expr):
                owner = parent.get(statement)
                if (
                    isinstance(
                        owner, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                    and owner.body[0] is statement
                ):
                    continue
            v = node.value
            new_v = None
            # 1) 含路径分隔符：按相对路径后缀逐段替换（自动消歧）
            if path_mapper and ("/" in v or "\\" in v):
                new_v, amb = path_mapper.map_string(v, pkg_ctx)
                for a in amb:
                    warnings.append(f"路径字符串片段 {a!r} 存在歧义，未替换")
            # 2) 无分隔符但处于路径语境：向左借兄弟片段消歧
            elif path_mapper and _in_path_context(node, parent):
                left = _gather_left_segments(node, parent)
                new_v, amb = path_mapper.map_bare(left, pkg_ctx)
                if amb:
                    warnings.append(f"路径字符串 {v!r} 存在歧义，未替换")
            # 3) 模块点分字符串（如 "core.engine"）
            if new_v is None and ("." in v or aggressive):
                new_v = mapper.map_dotted(v)
            if new_v and new_v != v:
                seg = ast.get_source_segment(src, node)
                if seg:
                    new_seg = _replace_string_literal(seg, new_v)
                    edits.append((off(node), off(node, True), new_seg.encode("utf-8")))

        elif isinstance(node, ast.Attribute):
            # 只处理最外层属性链，如 core.engine.run
            p = parent.get(node)
            if isinstance(p, ast.Attribute) and p.value is node:
                continue
            chain, cur = [], node
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if not isinstance(cur, ast.Name) or cur.id not in bound:
                continue
            chain.reverse()
            full_old, _ = bound[cur.id]
            mapped_full = mapper.map_dotted(".".join([full_old, *chain]))
            mapped_bound = mapper.map[full_old]
            if not mapped_full or not mapped_full.startswith(mapped_bound):
                continue
            suffix = mapped_full[len(mapped_bound):]       # 空串或以 . 开头
            new_text = new_local(cur.id) + suffix
            old_seg = data[off(cur):off(node, True)].decode("utf-8")
            if new_text != old_seg:
                edits.append((off(cur), off(node, True), new_text.encode("utf-8")))

        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            # 裸名使用：from core import worker 后直接 print(worker)
            p = parent.get(node)
            if isinstance(p, ast.Attribute) and p.value is node:
                continue                                # 已按属性链处理
            if node.id not in bound or in_import_span(node):
                continue
            nl = new_local(node.id)
            if nl != node.id:
                edits.append((off(node), off(node, True), nl.encode("utf-8")))

    for start, end, text in sorted(edits, reverse=True):
        data = data[:start] + text + data[end:]
    return data.decode("utf-8"), warnings


# ----------------------------------------------------------------------
# 其他文本文件：点分模块路径字面量替换
# ----------------------------------------------------------------------
DOTTED_TOKEN = re.compile(rf"(?<![\w./]){IDENT}(?:\.{IDENT})+(?![\w.])")


def rewrite_text_file(src: str, mapper: NameMapper) -> str:
    return DOTTED_TOKEN.sub(lambda m: mapper.map_dotted(m.group(0)) or m.group(0), src)


# ----------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Python 项目去语义化重命名工具（默认在副本上操作）")
    ap.add_argument("--project", required=True, help="项目根目录")
    ap.add_argument("--dry-run", action="store_true", help="只预览，不复制、不修改")
    ap.add_argument("--copy-to", default=None,
                    help="副本输出目录（默认：项目同级 <项目名>_obfuscated，已存在则自动加序号）")
    ap.add_argument("--in-place", action="store_true",
                    help="不复制，直接在原目录上修改（危险，先备份）")
    ap.add_argument("--keep", nargs="*", default=[], help="保留原名的文件/目录名")
    ap.add_argument("--keep-paths", nargs="*", type=project_relative_path, default=[],
                    help="保留指定相对路径，目录内的名称也会保留")
    ap.add_argument("--no-path-strings", action="store_true",
                    help="关闭路径字符串替换（os.path.join/Path/open 等场景）")
    ap.add_argument("--exts", nargs="*", default=[".pth",".json"], help="额外需要改名的扩展名，如 .sh")
    ap.add_argument("--scan-text", nargs="*", default=[], help="同步替换点分模块名的文本扩展名")
    ap.add_argument("--exclude", nargs="*", default=[], help="额外排除的目录名")
    ap.add_argument("--seed", type=int, default=None, help="随机种子")
    ap.add_argument("--aggressive-strings", action="store_true",
                    help="无点的单字符串也按模块名替换（可能误伤，慎用）")
    ap.add_argument("--map-out", default=None, help="映射 JSON 输出路径")
    args = ap.parse_args()

    root = Path(args.project).resolve()
    if not root.is_dir():
        sys.exit(f"目录不存在：{root}")

    origin = root
    if not args.in_place and not args.dry_run:
        if args.copy_to:
            dest = Path(args.copy_to).resolve()
            if dest.exists():
                sys.exit(f"副本目录已存在：{dest}，请更换 --copy-to 或先删除")
        else:
            dest = root.parent / f"{root.name}_obfuscated"
            n = 1
            while dest.exists():
                dest = root.parent / f"{root.name}_obfuscated_{n}"
                n += 1
        shutil.copytree(root, dest, ignore=shutil.ignore_patterns(*EXCLUDE_DIRS_DEFAULT))
        print(f"已复制项目副本：{origin}  ->  {dest}")
        root = dest

    norm = lambda e: e if e.startswith(".") else "." + e
    script_exts = {".py"} | {norm(e).lower() for e in args.exts}
    text_exts = {norm(e).lower() for e in args.scan_text}
    exclude = EXCLUDE_DIRS_DEFAULT | set(args.exclude)
    keep = set(args.keep) | ALWAYS_KEEP_FILES

    self_path = Path(__file__).resolve()
    if self_path.is_relative_to(root):
        keep.add(self_path.name)

    gen = name_generator(args.seed)
    rename_dirs, rename_files, py_files, fixed_paths = scan_project(
        root, exclude, keep, script_exts, set(args.keep_paths)
    )
    dir_map, file_map = build_path_maps(rename_dirs, rename_files, gen)

    module_map = {}
    for old, new in dir_map.items():
        module_map[dotted_of(Path(old), False)] = dotted_of(Path(new), False)
    for old, new in file_map.items():
        if old.endswith(".py"):
            module_map[dotted_of(Path(old), True)] = dotted_of(Path(new), True)
    for rel in fixed_paths:
        if rel.suffix == ".py" or (root / rel).is_dir():
            dotted = dotted_of(rel, rel.suffix == ".py")
            module_map.setdefault(dotted, dotted)
    mapper = NameMapper(module_map)

    path_mapper = None
    if not args.no_path_strings:
        # 保留的路径参与消歧，避免引用误指向其他目录下的同名资源。
        rel_map = {rel.as_posix(): rel.as_posix() for rel in fixed_paths}
        rel_map.update(dir_map)
        rel_map.update(file_map)
        path_mapper = PathMapper(rel_map) if rel_map else None

    dry = args.dry_run
    mode = "预演(dry-run)，不写入任何修改" if dry else (
        "正式执行（原地修改）" if args.in_place else "正式执行（作用于副本，原目录不动）")
    print(f"项目：{root}")
    print(f"模式：{mode}")
    print("=" * 60)

    # 1) 校验整批 Python 改写结果后再写回
    changed: dict[str, str] = {}
    warnings: list[str] = []
    for rel in py_files:
        p = root / rel
        try:
            src = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            warnings.append(f"{rel}：非 UTF-8 编码，跳过内容改写")
            continue
        pkg_ctx = list(rel.parent.parts)
        new_src, warns = rewrite_py_source(src, mapper, pkg_ctx,
                                           path_mapper, args.aggressive_strings)
        warnings.extend(f"{rel}：{w}" for w in warns)
        if new_src != src:
            try:
                ast.parse(new_src, filename=str(rel))
            except SyntaxError as error:
                sys.exit(
                    f"{rel}:{error.lineno}:{error.offset}："
                    f"混淆改写生成无效 Python：{error.msg}"
                )
            changed[rel.as_posix()] = new_src

    if not dry:
        for relative_path, new_src in changed.items():
            (root / relative_path).write_text(new_src, encoding="utf-8")

    # 2) 其他文本文件的点分路径替换
    changed_text = []
    if text_exts:
        for cur, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in exclude]
            for f in filenames:
                if Path(f).suffix.lower() not in text_exts:
                    continue
                p = Path(cur) / f
                try:
                    src = p.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                new_src = rewrite_text_file(src, mapper)
                if new_src != src:
                    changed_text.append(p.relative_to(root).as_posix())
                    if not dry:
                        p.write_text(new_src, encoding="utf-8")

    # 3) 映射 JSON
    map_out = Path(args.map_out) if args.map_out else \
        root.parent / f"{root.name}_name_mapping.json"
    mapping_doc = {
        "origin": str(origin),
        "project": str(root),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "dirs": dir_map,
        "files": file_map,
    }

    # 4) 打印变化
    print(f"[目录改名] {len(dir_map)} 个")
    for old, new in dir_map.items():
        print(f"  {old}  ->  {new}")
    print(f"[文件改名] {len(file_map)} 个")
    for old, new in file_map.items():
        print(f"  {old}  ->  {new}")
    print(f"[引用改写] .py 文件 {len(changed)} 个")
    for c in changed:
        print(f"  {c}")
    if changed_text:
        print(f"[文本替换] {len(changed_text)} 个")
        for c in changed_text:
            print(f"  {c}")
    if warnings:
        print("[警告]")
        for w in warnings:
            print(f"  {w}")

    if dry:
        print("=" * 60)
        print("dry-run 结束，未做任何修改。去掉 --dry-run 后正式执行。")
        return

    # 5) 实际改名：先在原父目录内改文件名，再自底向上改目录名
    for old, new in file_map.items():
        src = root / old
        os.rename(src, src.parent / Path(new).name)
    for old, new in sorted(dir_map.items(), key=lambda kv: -len(Path(kv[0]).parts)):
        src = root / old
        os.rename(src, src.parent / Path(new).name)

    map_out.write_text(json.dumps(mapping_doc, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print("=" * 60)
    print(f"完成。映射文件已保存：{map_out}")
    if not args.in_place:
        print(f"原目录未改动：{origin}")
        print(f"脱敏后的可部署副本：{root}")
    print("请妥善保管映射文件（含原名信息），并手工调整项目外部的引用。")


if __name__ == "__main__":
    main()
