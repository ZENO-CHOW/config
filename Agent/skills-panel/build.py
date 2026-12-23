"""在本目录运行 python3 build.py（Python 3.10+、PyYAML 6、tsc 5.9）。"""
import csv
import json
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

HERE: Path = Path(__file__).resolve().parent
ID: re.Pattern[str] = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")


def metadata(path: Path, include_ui: bool = True) -> dict[str, str]:
    source: str = path.read_text(encoding="utf-8-sig")
    parts: list[str] = re.split(r"^---[ \t]*$", source, maxsplit=2, flags=re.M)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError(f"{path}: 缺少 YAML 头")
    info: dict = yaml.safe_load(parts[1])
    if (not isinstance(info, dict) or info.get("name") != path.parent.name
            or not ID.fullmatch(path.parent.name)
            or not isinstance(info.get("description"), str) or not info["description"].strip()):
        raise ValueError(f"{path}: 请检查名称和描述")
    interface: Path = path.parent / "agents/openai.yaml"
    ui: dict = {}
    if include_ui and interface.is_file() and not interface.parent.is_symlink() and not interface.is_symlink():
        raw: dict = yaml.safe_load(interface.read_text(encoding="utf-8-sig"))
        ui = raw.get("interface", raw)
    return {"id": info["name"], "description": info["description"].strip(),
            "display": str(ui.get("display_name", "")),
            "short": str(ui.get("short_description", ""))}


def catalog(root: Path, tracked: set[str] | None = None) -> list[dict[str, str]]:
    if root.is_symlink():
        raise ValueError("请使用仓库内技能目录")
    entries: dict[str, dict[str, str]] = {}
    for path in sorted(root.glob("*/SKILL.md")):
        if tracked is not None and path.relative_to(root).as_posix() not in tracked:
            continue
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            continue
        name = path.parent.name
        entries[name] = metadata(path, tracked is None or f"{name}/agents/openai.yaml" in tracked)
    if not entries:
        raise ValueError("未找到技能")
    with (HERE / "guide.tsv").open(encoding="utf-8", newline="") as guide:
        notes: dict[str, dict[str, str]] = {r["id"]: r for r in csv.DictReader(guide, delimiter="\t")}
    items: list[dict[str, str]] = []
    for key in dict.fromkeys([*notes, *entries]):
        if key not in entries:
            continue
        entry: dict[str, str] = entries[key]
        defaults: dict[str, str] = dict(name=key, category="其他", icon="grid", tags="",
            brief="请查看技能原始说明。", input="见原始说明", output="见原始说明",
            example="请介绍用途和输入要求，先不要执行。")
        items.append(defaults | notes.get(key, {}) | entry)
    return items


def tracked_skills() -> list[dict[str, str]]:
    # Exclude untracked local drafts from the published snapshot.
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "*/SKILL.md", "*/agents/openai.yaml"],
                                    cwd=HERE.parent / "skills").decode().split("\0")
    return catalog(HERE.parent / "skills", set(files))


def build() -> str:
    skills: str = json.dumps(tracked_skills(), ensure_ascii=False).replace("<", r"\u003c")
    with tempfile.TemporaryDirectory() as tmp:
        bundle: Path = Path(tmp) / "panel.js"
        subprocess.run(["tsc", "--project", ".", "--outFile", str(bundle)], cwd=HERE, check=True)
        code: str = bundle.read_text(encoding="utf-8")
    shell: str = (HERE / "shell.html").read_text(encoding="utf-8")
    css: str = (HERE / "panel.css").read_text(encoding="utf-8")
    return shell.replace("/* STYLE */", css).replace("/* CODE */", code).replace(">CATALOG<", f">{skills}<")


if __name__ == "__main__":
    (HERE / "index.html").write_text(build(), encoding="utf-8")
