#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
release.py —— 项目发布打包脚本

功能：
    按指定的发布文件规则将项目源目录复制到独立的新目录。

用法：
    python release.py --src /path/to/project --dest /path/to/new_release --edition standard
    python release.py --src /path/to/project --dest /path/to/new_release --config /path/to/effective.json

注意：
    - 目标必须是新目录，并与源目录互不包含。
    - 文件规则可从本轮选定的发布配置加载。
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

# ============================ 可配置区域 ============================
#
# 每个 Edition 的策略由「排除规则」和「强制包含规则」组成：
#
#   排除规则：
#     dirs          : 目录名，任意层级命中即整个目录排除，支持 * ? 通配符
#     dir_paths     : 相对项目根目录的目录路径（精确匹配，用 / 分隔）
#     files         : 文件名，支持 * ? 通配符（如 "*.log"）
#     file_paths    : 相对项目根目录的文件路径（精确匹配，用 / 分隔），
#                     用于只排除某个特定位置的文件，而不影响同名文件
#     exts          : 扩展名（以 . 开头，如 ".pyc"），命中即排除
#     root_file_exts: 仅对项目根目录的文件按扩展名排除
#
#   强制包含规则（优先级最高，命中后无视上面所有排除规则）：
#     include       : 名称（支持通配符），任意层级的文件/目录命中即强制包含
#     include_paths : 相对项目根目录的路径（文件或目录），命中即强制包含；
#                     若指向目录，则整个目录原样复制，不再应用任何排除
#
#   注意：include（按名称）只对遍历时能到达的内容生效；
#   若要强制包含「已被排除的目录内部」的某个文件/目录，请用 include_paths
#   写出完整相对路径，例如 "node_modules/some-pkg"。
#
EDITIONS: dict[str, dict[str, list[str]]] = {

    # 标准发布：排除版本控制、IDE 配置、缓存和中间产物
    "standard": {
        "dirs": [
            ".git", ".svn", ".idea", ".vscode",
            "__pycache__", ".pytest_cache", ".mypy_cache",
            "node_modules", "dist", "build",
            "docs", "doc", "tests", "test", "examples",
            "train",
            "release",
        ],
        "dir_paths": ["dev"],
        "files": [".DS_Store", "Thumbs.db", "*.log", "*.tmp", ".env"],
        "file_paths": [],
        "exts": [".pyc", ".pyo", ".md", ".txt"],
        "root_file_exts": [],
        "include": [],
        "include_paths": [],
    },
}


# ==================================================================


def match_any(name: str, patterns: list[str]) -> bool:
    """判断名称是否命中任一通配模式。"""
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def norm_paths(paths: list[str]) -> set[str]:
    """将路径列表统一为正斜杠、去首尾斜杠的形式，便于比较。"""
    return {p.replace("\\", "/").strip("/") for p in paths}


def is_under(rel: str, roots: set[str]) -> bool:
    """判断相对路径 rel 是否等于或位于 roots 中某路径之下。"""
    return any(rel == r or rel.startswith(r + "/") for r in roots)


def copy_project(src: Path, dst: Path, rules: dict[str, list[str]]) -> tuple[int, int]:
    """
    按策略将 src 整体复制到 dst。

    优先级：强制包含 > 排除规则。
    返回 (已复制文件数, 已跳过文件数)。
    """
    copied = 0
    skipped = 0
    ex_dir_paths = norm_paths(rules["dir_paths"])
    ex_file_paths = norm_paths(rules.get("file_paths", []))
    root_file_exts = set(rules.get("root_file_exts", []))
    inc_paths = norm_paths(rules["include_paths"])
    inc_names = rules["include"]

    included_roots: set[str] = set()  # 被强制包含的目录：其下内容不再做任何排除
    blocked_roots: set[str] = set()  # 被排除但因含强制包含项而继续深入的目录

    for root, dirs, files in os.walk(src, topdown=True):
        rel_root_path = Path(root).relative_to(src)
        rel_root = "" if str(rel_root_path) == "." else rel_root_path.as_posix()
        in_forced = bool(rel_root) and is_under(rel_root, included_roots)
        in_blocked = bool(rel_root) and is_under(rel_root, blocked_roots)

        def join(base: str, name: str) -> str:
            return f"{base}/{name}" if base else name

        # ---- 目录过滤：原地修改 dirs，被排除的目录不再深入 ----
        kept_dirs = []
        for d in dirs:
            rel_d = join(rel_root, d)

            # 1) 位于强制包含目录之下：直接保留
            if in_forced:
                kept_dirs.append(d)
                continue

            # 2) 命中强制包含：整个目录不再应用排除规则
            if match_any(d, inc_names) or rel_d in inc_paths:
                included_roots.add(rel_d)
                blocked_roots.discard(rel_d)
                kept_dirs.append(d)
                print(f"  [强制包含目录] {rel_d}/")
                continue

            # 3) 命中排除规则
            if in_blocked or match_any(d, rules["dirs"]) or rel_d in ex_dir_paths:
                # 若其子孙中有强制包含的路径，则留一条通道继续深入
                if any(p.startswith(rel_d + "/") for p in inc_paths):
                    blocked_roots.add(rel_d)
                    kept_dirs.append(d)
                elif not in_blocked:
                    print(f"  [排除目录] {rel_d}/")
                continue

            kept_dirs.append(d)
        dirs[:] = kept_dirs

        # ---- 文件过滤与复制 ----
        target_dir = dst / Path(rel_root) if rel_root else dst
        for f in files:
            rel_f = join(rel_root, f)
            ext = os.path.splitext(f)[1].lower()

            # 1) 强制包含：无条件复制
            forced = in_forced or match_any(f, inc_names) or rel_f in inc_paths
            if not forced:
                # 2) 位于被排除目录的“通道”中：静默跳过
                if in_blocked:
                    skipped += 1
                    continue
                # 3) 命中排除规则：跳过
                if (match_any(f, rules["files"]) or ext in rules["exts"]
                        or (not rel_root and ext in root_file_exts)
                        or rel_f in ex_file_paths):
                    print(f"  [排除文件] {rel_f}")
                    skipped += 1
                    continue
            elif not in_forced:
                print(f"  [强制包含文件] {rel_f}")

            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(root) / f, target_dir / f)
            copied += 1

    return copied, skipped


def load_copy_rules(config: Path | None, step: str, edition: str | None) -> dict[str, list[str]]:
    settings: dict[str, Any] = {}
    if config is not None:
        data: Any = json.loads(config.expanduser().read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get(step, {}), dict):
            raise ValueError(f"配置中的 {step} 必须是一个 JSON 对象")
        settings = data.get(step, {})

    selected_edition: Any = edition if edition is not None else settings.get("edition")
    defaults: dict[str, list[str]] = {name: [] for name in EDITIONS["standard"]}
    if selected_edition is not None:
        if not isinstance(selected_edition, str) or selected_edition.lower() not in EDITIONS:
            raise ValueError(f"未知的 Edition：{selected_edition}，可选值：{', '.join(EDITIONS)}")
        defaults.update(EDITIONS[selected_edition.lower()])
    elif "file_rules" not in settings:
        raise ValueError(f"请指定 --edition，或在 {step} 配置中设置 edition 或 file_rules")

    overrides: Any = settings.get("file_rules", {})
    if not isinstance(overrides, dict):
        raise ValueError(f"{step}.file_rules 必须是一个 JSON 对象")
    for name, patterns in overrides.items():
        if name not in defaults:
            raise ValueError(f"未知的文件规则：{step}.file_rules.{name}")
        if not isinstance(patterns, list) or not all(isinstance(pattern, str) for pattern in patterns):
            raise ValueError(f"{step}.file_rules.{name} 必须是字符串列表")
    return defaults | overrides


def main() -> int:
    parser = argparse.ArgumentParser(
        description="按指定的发布文件规则将项目文件复制到新目录。"
    )
    parser.add_argument("--src", type=Path, required=True, help="项目源目录")
    parser.add_argument("--dest", type=Path, required=True, help="新的发布目录")
    parser.add_argument(
        "-e", "--edition",
        help=f"发布版本类型，可选：{', '.join(EDITIONS)}",
    )
    parser.add_argument("--config", type=Path, help="本次选定的基础配置或项目与客户的专用配置")
    parser.add_argument("--step", default="copy", choices=("copy", "obfuscate", "compile", "encrypt", "package"))

    args = parser.parse_args()

    try:
        rules: dict[str, list[str]] = load_copy_rules(args.config, args.step, args.edition)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    project_dir: Path = args.src.expanduser().resolve()
    destination: Path = args.dest.expanduser()
    release_dir: Path = destination.resolve()
    if not project_dir.is_dir():
        parser.error(f"项目源目录不存在：{project_dir}")
    if release_dir.is_relative_to(project_dir) or project_dir.is_relative_to(release_dir):
        parser.error("源目录和发布目录必须互相独立")
    if destination.is_symlink() or release_dir.exists():
        parser.error(f"发布目录已存在：{destination}")

    print(f"项目目录  : {project_dir}")
    print(f"发布目录  : {release_dir}")
    print(f"发布阶段  : {args.step}")
    print("-" * 60)

    release_dir.mkdir(parents=True)

    copied, skipped = copy_project(project_dir, release_dir, rules)

    print("-" * 60)
    print(f"完成：复制 {copied} 个文件，排除 {skipped} 个文件。")
    print(f"发布包位置：{release_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
