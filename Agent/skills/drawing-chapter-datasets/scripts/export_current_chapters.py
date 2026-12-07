"""Export frozen drawing chapters from a completed source_first run."""

from __future__ import annotations

import argparse
import json
import lzma
from contextlib import closing
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import sys
from tempfile import NamedTemporaryFile
from typing import Any, IO, TypedDict
import zlib


class ChapterEntry(TypedDict):
    section_number: str | None
    source_text: str


CHAPTER_NUMBER: re.Pattern[str] = re.compile(r"^(\d+)(?:[.．、]?[^\S\n]+|[、．])")


def find_run(project: Path, run_id: str | None) -> Path:
    run_root: Path = project / "outputs" / "review_runs"
    candidate: Path
    for candidate in sorted(run_root.iterdir(), reverse=True):
        if run_id is not None and run_id != candidate.name:
            continue
        report: Path = candidate / "processing_review" / "project_execution.json"
        if not report.is_file():
            continue
        execution: dict[str, Any] = json.loads(report.read_text(encoding="utf-8"))
        if (
            execution.get("engine") == "source_first"
            and execution.get("run_id") == candidate.name
            and execution.get("state") == "completed"
        ):
            return candidate
    requested: str = run_id if run_id is not None else "最近一次"
    raise FileNotFoundError(f"{run_root} 下找不到 {requested} 已完成的 source_first 运行")


def load_materials(run: Path) -> dict[str, Any]:
    database: Path = (run / "processing_review" / "source_first.sqlite3").resolve()
    if not database.is_file():
        raise FileNotFoundError(database)
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        stored: tuple[str | bytes] | None = connection.execute(
            "SELECT a.payload FROM source_first_heads h JOIN source_first_artifacts a "
            "USING(aggregate_type, aggregate_id, revision) "
            "WHERE h.aggregate_type = 'run_materials' AND h.aggregate_id = ?",
            (run.name,),
        ).fetchone()
    if stored is None:
        raise ValueError(f"{database} 中没有运行 {run.name} 的冻结分章资料")
    payload: str | bytes = stored[0]
    if isinstance(payload, bytes):
        # SQLite also keeps historical payload revisions in these two compressed formats.
        if payload.startswith(b"SRL1\x00"):
            payload = lzma.decompress(payload[5:]).decode("utf-8")
        elif payload.startswith(b"SRZ1\x00"):
            payload = zlib.decompress(payload[5:]).decode("utf-8")
        else:
            raise ValueError(f"{database} 使用了未知的运行资料存储格式")
    materials: dict[str, Any] = json.loads(payload)
    return materials


def group_by_drawing(materials: dict[str, Any]) -> dict[str, list[ChapterEntry]]:
    source_names: dict[str, str] = {
        snapshot["source_id"]: PureWindowsPath(snapshot["file_name"]).stem
        for snapshot in materials["snapshots"]
    }
    drawings: dict[str, list[ChapterEntry]] = {name: [] for name in source_names.values()}
    chapter: dict[str, Any]
    for chapter in materials["chapters"]:
        name: str = source_names[chapter["source_id"]]
        reading: dict[str, Any] | None = chapter["reading"]
        if reading is None or reading["contract_version"] != "section-reading-v1":
            raise ValueError(f"{name} 的冻结资料没有可导出的 section-reading-v1 分章")
        node: dict[str, Any]
        for node in reading["nodes"]:
            kind: str = node["kind"]
            if kind == "non_review":
                continue
            text: str = node["text"]
            if not text:
                continue  # A synthetic parent can have no source text.
            number: str | None
            if kind == "chapter" and reading.get("model_id") == "host:whole-drawing-fallback":
                number = None
            elif kind == "chapter":
                match: re.Match[str] | None = CHAPTER_NUMBER.match(text)
                number = match[1] if match is not None else None
            elif kind == "section":
                number = node.get("section_key")
            else:
                raise ValueError(f"{name} 的冻结分章含未知节点类型 {kind!r}")
            drawings[name].append({"section_number": number, "source_text": text})
    return drawings


def write_json(path: Path, entries: list[ChapterEntry]) -> None:
    stream: IO[str] = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
    )
    pending: Path = Path(stream.name)
    try:
        with stream:
            stream.write(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--output-dir", type=Path)
    args: argparse.Namespace = parser.parse_args()
    project: Path = args.project_dir.resolve(strict=True)
    run: Path = find_run(project, args.run_id)
    output: Path = args.output_dir or project / "intermediates" / "current_chapters"
    drawings: dict[str, list[ChapterEntry]] = group_by_drawing(load_materials(run))
    output.mkdir(parents=True, exist_ok=True)
    print(f"运行 {run.name} → {output.resolve()}")
    expected_files: set[Path] = set()
    name: str
    entries: list[ChapterEntry]
    for name, entries in drawings.items():
        path: Path = output / f"{name}_chapters.json"
        write_json(path, entries)
        expected_files.add(path)
        print(f"{path.name}  {len(entries)} 条")
    extra: Path
    for extra in sorted(set(output.glob("*_chapters.json")) - expected_files):
        print(f"本轮未包含这份已有文件：{extra.name}", file=sys.stderr)


if __name__ == "__main__":
    main()
