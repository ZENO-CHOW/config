#!/usr/bin/env python3
"""为离线机器解析并下载整套 wheel（跨平台打包用）。

为什么不直接用 pip download：
  pip 的 --platform/--python-version/--abi 只影响 wheel 文件名标签匹配；
  依赖里的环境标记（sys_platform / python_version）仍然按【打包机本机】
  求值（pip/_internal/req/req_install.py 的 match_markers -> Marker.evaluate）。
  所以在 Windows 上给 Linux 打包时，uvloop（sys_platform != "win32"）和
  exceptiongroup（python_version < "3.11"）会被静默丢掉，服务器装不上。

本脚本的做法：
  * 走 PEP 503 simple 索引（镜像即可，不需要 JSON API），带重试
  * 用 pip 自带的 vendored packaging 判轮子标签/版本/Requires-Python
  * 依赖元数据直接从下载到的 wheel 的 *.dist-info/METADATA 读
  * 环境标记用「目标机」的假环境求值
  * 迭代到不动点，约束收紧时重选版本
  * 直接落盘、按索引里的 sha256 校验，最后写 SHA256SUMS.txt(LF) 和 lock 文件

用法示例：
  python fetch_wheels.py -r requirements.txt -o wheels --python 3.10 --platform linux --glibc 2.28
  python fetch_wheels.py -r requirements.txt -o wheels --python 3.10 --platform windows
"""

import argparse
import collections
import hashlib
import os
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from email.parser import Parser as MailParser
from html.parser import HTMLParser

from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename
from pip._vendor.packaging.version import InvalidVersion, Version

DEFAULT_INDEXES = [
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://pypi.org/simple",
]
TOOL_PACKAGES = ("pip", "setuptools", "wheel")
# lock 文件只列运行期依赖：构建工具链单独放在 wheels 里，用 --upgrade 那一步装
LOCK_EXCLUDE = TOOL_PACKAGES + ("packaging",)
UA = {"User-Agent": "offline-wheelhouse-builder/2.0"}

OPT = None  # 解析后的命令行参数（main 里赋值）


# --------------------------------------------------------------------------- http
def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"抓取失败 {url}: {last}")


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        d = dict(attrs)
        if d.get("href"):
            self.items.append(d)


def index_files(name):
    """该包在索引里的 wheel 列表"""
    errs = []
    for base in OPT.index:
        url = f"{base}/{name}/"
        try:
            html = fetch(url).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            errs.append(f"{base}: {e}")
            continue
        p = _Links()
        p.feed(html)
        out = []
        for a in p.items:
            full = urllib.parse.urljoin(url, a["href"])
            fn = urllib.parse.unquote(urllib.parse.urlparse(full).path.rsplit("/", 1)[-1])
            if not fn.endswith(".whl"):
                continue
            frag = urllib.parse.urlparse(full).fragment
            out.append(
                {
                    "filename": fn,
                    "url": full,
                    "sha256": frag[len("sha256="):] if frag.startswith("sha256=") else "",
                    "requires_python": a.get("data-requires-python", "") or "",
                    "yanked": "data-yanked" in a,
                }
            )
        if out:
            return out
        errs.append(f"{base}: 索引里没有 wheel")
    raise RuntimeError(f"{name} 索引抓取失败\n   " + "\n   ".join(errs))


# --------------------------------------------------------------------------- tags
def glibc_min(tag):
    if tag.startswith("manylinux1"):
        return 5
    if tag.startswith("manylinux2010"):
        return 12
    if tag.startswith("manylinux2014"):
        return 17
    if tag.startswith("manylinux_"):
        parts = tag.split("_")
        if len(parts) >= 3 and parts[1].isdigit():
            return int(parts[2])
    return None


def wheel_score(filename):
    """目标机能装的最高优先级（数字越小越好）；None = 装不了"""
    try:
        _, _, _, tags = parse_wheel_filename(filename)
    except Exception:
        return None
    best = None
    for t in tags:
        if t.abi == "none" and t.platform == "any":
            if t.interpreter not in ("py3", "py2.py3", OPT.py_tag):
                continue
            score = 0
        elif OPT.platform == "linux":
            if t.interpreter != OPT.py_tag or not t.platform.startswith("manylinux"):
                continue
            if not t.platform.endswith(OPT.machine):
                continue
            g = glibc_min(t.platform)
            if g is None or g > OPT.glibc:
                continue
            score = g
        elif OPT.platform == "windows":
            if t.interpreter != OPT.py_tag or "win" not in t.platform:
                continue
            if OPT.machine not in t.platform:
                continue
            score = 10
        else:
            continue
        if best is None or score < best:
            best = score
    return best


def requires_python_ok(rp):
    if not rp:
        return True
    try:
        return Version(OPT.python_full) in SpecifierSet(rp, prereleases=True)
    except Exception:
        return True


# ------------------------------------------------------------------------ metadata
_meta_cache = {}


def wheel_metadata(path):
    if path in _meta_cache:
        return _meta_cache[path]
    with zipfile.ZipFile(path) as z:
        target = next((n for n in z.namelist() if n.endswith(".dist-info/METADATA")), None)
        if target is None:
            raise RuntimeError(f"{os.path.basename(path)} 里没有 METADATA")
        text = z.read(target).decode("utf-8", "replace")
    reqs = MailParser().parsestr(text).get_all("Requires-Dist") or []
    _meta_cache[path] = reqs
    return reqs


def parse_requires(raws):
    out = []
    for raw in raws:
        try:
            out.append(Requirement(raw))
        except Exception:
            pass
    return out


def target_env(extra=""):
    env = {
        "implementation_name": "cpython",
        "implementation_version": OPT.python_full,
        "os_name": "posix" if OPT.platform == "linux" else "nt",
        "platform_machine": OPT.machine,
        "platform_release": "",
        "platform_system": "Linux" if OPT.platform == "linux" else "Windows",
        "platform_version": "",
        "python_full_version": OPT.python_full,
        "platform_python_implementation": "CPython",
        "python_version": OPT.python,
        "sys_platform": "linux" if OPT.platform == "linux" else "win32",
        "extra": extra,
    }
    return env


def marker_ok(req, extras):
    if req.marker is None:
        return True
    for ex in set(extras) | {""}:
        try:
            if req.marker.evaluate(target_env(ex)):
                return True
        except Exception:
            pass
    return False


# ---------------------------------------------------------------------- candidates
_pkg_files = {}


def candidates(name):
    if name in _pkg_files:
        return _pkg_files[name]
    by_version = collections.defaultdict(list)
    for f in index_files(name):
        if f["yanked"] or not requires_python_ok(f["requires_python"]):
            continue
        score = wheel_score(f["filename"])
        if score is None:
            continue
        try:
            _, ver, _, _ = parse_wheel_filename(f["filename"])
        except Exception:
            continue
        if ver.is_prerelease:
            continue
        by_version[ver].append((score, f))
    rows = []
    for ver, lst in by_version.items():
        lst.sort(key=lambda x: x[0])
        rows.append((ver, lst[0][1]))
    rows.sort(key=lambda x: x[0], reverse=True)
    _pkg_files[name] = rows
    return rows


def download(f):
    os.makedirs(OPT.out, exist_ok=True)
    path = os.path.join(OPT.out, f["filename"])
    if os.path.exists(path):
        if not f["sha256"]:
            return path
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() == f["sha256"]:
            return path
    blob = fetch(f["url"], tries=3)
    if f["sha256"] and hashlib.sha256(blob).hexdigest() != f["sha256"]:
        raise RuntimeError(f"sha256 校验失败: {f['filename']}")
    with open(path, "wb") as fh:
        fh.write(blob)
    return path


# ------------------------------------------------------------------------ resolve
def read_roots():
    roots = []
    with open(OPT.requirements, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("-"):
                print(f"  ! 跳过无法解析的行: {s}", file=sys.stderr)
                continue
            r = Requirement(s)
            roots.append((canonicalize_name(r.name), r.specifier, set(r.extras)))
    if not OPT.no_tools:
        for pkg in TOOL_PACKAGES:
            roots.append((pkg, SpecifierSet(""), set()))
    return roots


def resolve():
    roots = read_roots()
    specs = collections.defaultdict(list)
    extras = collections.defaultdict(set)
    assign = {}
    expanded = set()
    for _round in range(12):
        changed = False
        queue = collections.deque(roots)
        guard = 0
        while queue:
            guard += 1
            if guard > 8000:
                raise RuntimeError("依赖解析陷入循环")
            name, spec, ex = queue.popleft()
            specs[name].append(spec)
            extras[name] |= ex

            total = SpecifierSet("")
            for s in specs[name]:
                total &= s

            cur = assign.get(name)
            if cur is None or not total.contains(cur[0], prereleases=True):
                chosen = None
                for ver, f in candidates(name):
                    if total.contains(ver, prereleases=False):
                        chosen = (ver, f)
                        break
                if chosen is None:
                    raise RuntimeError(f"找不到满足 {name}{total} 的兼容 wheel")
                assign[name] = chosen
                cur = chosen
                changed = True

            key = (name, cur[0], frozenset(extras[name]))
            if key in expanded:
                continue
            expanded.add(key)

            path = download(cur[1])
            for r in parse_requires(wheel_metadata(path)):
                if not marker_ok(r, extras[name]):
                    continue
                queue.append((canonicalize_name(r.name), r.specifier, set(r.extras)))
        if not changed:
            return assign
    return assign


def verify(assign):
    problems = []
    for name, (ver, f) in sorted(assign.items()):
        path = os.path.join(OPT.out, f["filename"])
        for r in parse_requires(wheel_metadata(path)):
            if r.marker is not None:
                try:
                    if not r.marker.evaluate(target_env("")):
                        continue
                except Exception:
                    pass
            child = canonicalize_name(r.name)
            if child not in assign:
                problems.append(f"{name}=={ver} 依赖 {child}{r.specifier}，没解析到")
            elif not r.specifier.contains(assign[child][0], prereleases=True):
                problems.append(f"{name}=={ver} 依赖 {child}{r.specifier}，实际 {assign[child][0]}")
    return problems


def write_textlf(path, lines):
    """统一用 LF 写出：Windows 生成的 CRLF 会让 Linux 的 sha256sum -c 全部失败"""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    global OPT
    ap = argparse.ArgumentParser(description="为离线机器打包 Python wheel")
    ap.add_argument("-r", "--requirements", default="requirements.txt")
    ap.add_argument("-o", "--out", default="wheels")
    ap.add_argument("--python", default="3.10", help="目标主次版本，如 3.10 / 3.12")
    ap.add_argument("--python-full", default=None, help="默认取 --python + .0")
    ap.add_argument("--platform", default="linux", choices=["linux", "windows"])
    ap.add_argument("--machine", default=None, help="linux 默认 x86_64，windows 默认 amd64")
    ap.add_argument("--glibc", type=int, default=28, help="目标机 glibc 小版本，如 2.28 -> 28")
    ap.add_argument("--index", action="append", default=None, help="可重复；默认清华 + pypi")
    ap.add_argument("--no-tools", action="store_true", help="不额外下载 pip/setuptools/wheel")
    OPT = ap.parse_args()

    OPT.index = OPT.index or DEFAULT_INDEXES
    OPT.python_full = OPT.python_full or (OPT.python + ".0")
    OPT.py_tag = "cp" + OPT.python.replace(".", "")
    OPT.machine = OPT.machine or ("x86_64" if OPT.platform == "linux" else "amd64")

    print(f"目标: {OPT.platform}/{OPT.machine}/CPython {OPT.python} "
          f"(glibc<=2.{OPT.glibc} if linux)")
    assign = resolve()
    print(f"解析到 {len(assign)} 个包")

    problems = verify(assign)
    if problems:
        print("\n!! 依赖一致性问题:")
        for p in problems:
            print("   ", p)
    else:
        print("依赖图一致性校验: 通过")

    keep = {f["filename"] for _, f in assign.values()}
    for fn in os.listdir(OPT.out):
        if fn.endswith(".whl") and fn not in keep:
            os.remove(os.path.join(OPT.out, fn))

    lock, sums = [], []
    total = 0
    for name in sorted(assign):
        ver, f = assign[name]
        size = os.path.getsize(os.path.join(OPT.out, f["filename"]))
        total += size
        print(f"  {f['filename']:<72} {size/1048576:6.2f} MB")
        if name not in LOCK_EXCLUDE:
            lock.append(f"{name}=={ver}")
        sums.append(f"{hashlib.sha256(open(os.path.join(OPT.out, f['filename']), 'rb').read()).hexdigest()}"
                    f"  {f['filename']}")

    write_textlf(os.path.join(OPT.out, "requirements.lock.txt"), lock)
    write_textlf(os.path.join(OPT.out, "SHA256SUMS.txt"), sums)
    # requirements.txt 旁边也放一份，方便直接 `-r requirements.lock.txt`
    lock_beside = os.path.join(os.path.dirname(os.path.abspath(OPT.requirements)),
                               "requirements.lock.txt")
    write_textlf(lock_beside, lock)

    print(f"\n合计 {len(assign)} 个 wheel, {total/1048576:.1f} MB")
    print(f"已写 {os.path.join(OPT.out, 'SHA256SUMS.txt')}（LF 换行）")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
