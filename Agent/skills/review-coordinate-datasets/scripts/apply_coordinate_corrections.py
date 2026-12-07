"""同步已核对的校审坐标。默认只校验，不写入分图结果和索引。"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from math import isfinite
from pathlib import Path
from typing import Any
from uuid import uuid4

import fitz


def read_json(path: Path, originals: dict[Path, bytes]) -> Any:
    payload: bytes = path.read_bytes()
    originals[path] = payload
    return json.loads(payload.decode("utf-8-sig"))


def named_file(folder: Path, filename: str) -> Path:
    if Path(filename).name != filename or not filename.endswith("_instruction.json"):
        raise ValueError(f"分图结果文件名无效：{filename}")
    path: Path = (folder / filename).resolve()
    if path.parent != folder:
        raise ValueError(f"分图结果文件在标注目录之外：{filename}")
    return path


def page_bounds(project: Path, drawing: dict[str, Any]) -> list[fitz.Rect]:
    pdf: Path = (project / drawing["original_pdf"]).resolve()
    if not pdf.is_relative_to(project) or pdf.suffix.casefold() != ".pdf":
        raise ValueError(f"原图路径无效：{pdf}")
    with fitz.open(pdf) as document:
        return [page.rect for page in document]


def check_rectangle(coords: object, rect: fitz.Rect, label: str) -> None:
    if not isinstance(coords, list) or len(coords) != 4 or any(
        not isinstance(point, list) or len(point) != 2 or any(
            type(value) not in (int, float) or not isfinite(value) for value in point
        ) for point in coords
    ):
        raise ValueError(f"{label} 必须是四个有限坐标点")
    left: float
    top: float
    right: float
    bottom: float
    left, top = coords[0]
    right, bottom = coords[2]
    if coords != [[left, top], [right, top], [right, bottom], [left, bottom]]:
        raise ValueError(f"{label} 的矩形点序应为左上、右上、右下、左下")
    if not (rect.x0 <= left < right <= rect.x1 and rect.y0 <= top < bottom <= rect.y1):
        raise ValueError(f"{label} 的矩形超出 PDF 页面或面积为零")


def verified_regions(
    correction: dict[str, Any], annotation: dict[str, Any], bounds: list[fitz.Rect], label: str,
) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = correction["regions"]
    if not isinstance(regions, list) or not regions:
        raise ValueError(f"{label} 缺少原文区域")
    region: dict[str, Any]
    for region in regions:
        if not isinstance(region, dict) or not isinstance(region.get("role"), str) or not region["role"].strip():
            raise ValueError(f"{label} 的原文区域缺少 role")
        page: object = region.get("page_index")
        if type(page) is not int or not 0 <= page < len(bounds):
            raise ValueError(f"{label} 的原文区域页码无效：{page!r}")
        check_rectangle(region.get("coords"), bounds[page], label)
        snippets: object = region.get("overlapping_ocr_text", [])
        if not isinstance(snippets, list) or any(not isinstance(text, str) for text in snippets):
            raise ValueError(f"{label} 的 overlapping_ocr_text 必须是字符串列表")
        region["overlapping_ocr_text"] = snippets
    if regions[0]["page_index"] != annotation["page_index"]:
        raise ValueError(f"{label} 的主页发生变化，需要先核对输出的来源页关联")
    return regions


def prepare(
    project: Path, plan_path: Path,
) -> tuple[dict[Path, bytes], dict[Path, bytes], dict[str, int]]:
    folder: Path = (project / "intermediates" / "coordinate_golden_data").resolve()
    if not folder.is_relative_to(project):
        raise ValueError(f"坐标标注目录在项目之外：{folder}")
    originals: dict[Path, bytes] = {}
    index: Path = folder / "坐标标注索引.json"
    if index.resolve().parent != folder:
        raise ValueError(f"坐标标注索引在标注目录之外：{index}")
    manifest: dict[str, Any] = read_json(index, originals)
    if (manifest.get("project") != project.name or manifest.get("coordinate_space") != "pdf_display_pt"
            or manifest.get("point_origin") != "top_left" or manifest.get("page_index_base") != 0
            or manifest.get("row_index_base") != 0):
        raise ValueError("坐标索引必须属于当前项目，并采用左上原点、零基页码和行号的 PDF 显示点坐标")
    plan: dict[str, Any] = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    corrections: list[dict[str, Any]] = plan["corrections"]
    if not isinstance(corrections, list) or not corrections:
        raise ValueError("修正计划必须包含至少一条 corrections")
    drawings: dict[str, dict[str, Any]] = {entry["coordinate_dataset"]: entry for entry in manifest["sources"]}
    if len(drawings) != len(manifest["sources"]):
        raise ValueError("坐标索引包含重复的分图文件")

    tables: dict[Path, list[dict[str, Any]]] = {}
    bounds: dict[Path, list[fitz.Rect]] = {}
    changed: dict[str, int] = {}
    seen: set[tuple[Path, str]] = set()
    correction: dict[str, Any]
    for correction in corrections:
        filename: str = correction["coordinate_dataset"]
        result_id: str = correction["result_id"]
        label: str = f"{filename} / {result_id}"
        path: Path = named_file(folder, filename)
        identity: tuple[Path, str] = (path, result_id)
        if identity in seen or filename not in drawings:
            raise ValueError(f"修正计划包含重复意见或未知图纸：{label}")
        seen.add(identity)
        drawing: dict[str, Any] = drawings[filename]
        matches: list[dict[str, Any]] = [row for row in drawing["rows"] if row["result_id"] == result_id]
        if len(matches) != 1:
            raise ValueError(f"坐标索引中的意见 ID 无法唯一匹配：{label}")
        annotation: dict[str, Any] = matches[0]
        if path not in tables:
            table: list[dict[str, Any]] = read_json(path, originals)
            indices: list[int] = [entry["row_index"] for entry in drawing["rows"]]
            if (not isinstance(table, list) or len(indices) != len(table)
                    or any(type(value) is not int for value in indices) or set(indices) != set(range(len(table)))):
                raise ValueError(f"分图结果和索引的行号或条数不一致：{filename}")
            tables[path] = table
            bounds[path] = page_bounds(project, drawing)
        rows: list[dict[str, Any]] = tables[path]
        row_index: int = annotation["row_index"]
        row: dict[str, Any] = rows[row_index]
        if row["texts"] != annotation["opinion"] or row.get("id", result_id) != result_id:
            raise ValueError(f"分图结果的意见与坐标索引不一致：{label}")
        digest: str = hashlib.sha256(row["design_original_text"].encode("utf-8")).hexdigest()
        if digest != correction["design_original_sha256"]:
            raise ValueError(f"展示原文在核对后已变化：{label}")
        if row["coords"] != annotation["expected_coords"] or row["coords"] != correction["before_coords"]:
            raise ValueError(f"修改前坐标与索引或修正计划不一致：{label}")
        regions: list[dict[str, Any]] = verified_regions(correction, annotation, bounds[path], label)
        coords: list[list[float]] = regions[0]["coords"]
        if row["coords"] != coords or row["text_position_coord"] != coords[1] or annotation["regions"] != regions:
            row.update(coords=coords, text_position_coord=coords[1])
            annotation.update(expected_coords=coords, regions=regions)
            changed[filename] = changed.get(filename, 0) + 1

    updated: dict[Path, bytes] = {
        path: encode_json(rows) for path, rows in tables.items() if path.name in changed
    }
    if changed:
        updated[index] = encode_json(manifest)
    return originals, updated, changed


def encode_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def apply(project: Path, originals: dict[Path, bytes], updated: dict[Path, bytes]) -> Path:
    backup_root: Path = (project / "intermediates" / "coordinate_golden_backups").resolve()
    if not backup_root.is_relative_to(project):
        raise ValueError(f"备份目录在项目之外：{backup_root}")
    backup: Path = backup_root / f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    staging: Path = backup / "staging"
    staging.mkdir(parents=True)
    path: Path
    for path in updated:
        (backup / path.name).write_bytes(originals[path])
        (staging / path.name).write_bytes(updated[path])
    replaced: list[Path] = []
    try:
        for path in updated:
            if path.read_bytes() != originals[path]:
                raise RuntimeError(f"准备写入期间文件发生变化：{path}")
            (staging / path.name).replace(path)
            replaced.append(path)
        if any(path.read_bytes() != updated[path] for path in replaced):
            raise RuntimeError("写入后的分图或索引与已核对内容不一致")
    except (OSError, RuntimeError):
        for path in reversed(replaced):
            if path.read_bytes() == updated[path]:
                recovery: Path = staging / path.name
                recovery.write_bytes(originals[path])
                recovery.replace(path)
        raise
    staging.rmdir()
    return backup


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="包含 intermediates/coordinate_golden_data 的项目目录")
    parser.add_argument("plan", type=Path, help="已核对的坐标修正计划 JSON")
    parser.add_argument("--apply", action="store_true", help="备份并同步分图结果和坐标索引")
    arguments: argparse.Namespace = parser.parse_args()
    project: Path = arguments.project.resolve(strict=True)
    originals: dict[Path, bytes]
    updated: dict[Path, bytes]
    changed: dict[str, int]
    originals, updated, changed = prepare(project, arguments.plan)
    backup: Path | None = apply(project, originals, updated) if arguments.apply and updated else None
    print(json.dumps({"project": project.name, "changed_rows": sum(changed.values()), "by_drawing": changed,
                      "mode": "apply" if arguments.apply else "preview", "backup": str(backup) if backup else None},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
