"""Inspect a PDF or create an audited editable DXF through the repository MCP server."""

import argparse
import asyncio
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import ezdxf
import pymupdf
from source import Grid, Sheet

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = SKILL / "references" / "second-floor.json"


def readback(path, cfg, shx):
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    if audit.errors or audit.fixes:
        raise ValueError(f"DXF 回读有 {len(audit.errors)} 个错误和 {len(audit.fixes)} 个修复")
    m = doc.modelspace()
    values = [round(e.get_measurement(), 3) for e in m.query("DIMENSION")]
    if values != cfg.get("dim_values", []):
        raise ValueError("DXF 实测标注与配置不一致")
    stats = {
        "shx": shx,
        "bars": len(m.query("INSERT")),
        "masks": len(m.query("WIPEOUT")),
        "text": len(m.query("TEXT")),
        "circles": len(m.query("CIRCLE")),
        "dimensions": len(values),
    }
    for key, value in cfg.get("expected", {}).items():
        if stats[key] != value:
            raise ValueError(f"{key} 回读数量为 {stats[key]}，预期 {value}")
    return stats


async def generate(pdf, cfg, sheet, target, dpi):
    # In-memory MCP keeps the plugin and the PDF reader in the same Python environment.
    from mcp.shared.memory import create_connected_server_and_client_session

    sys.path.insert(0, str(SKILL.parents[1] / "server"))
    from server import mcp

    script = f"from rebuild import rebuild\nrebuild({str(pdf)!r}, {cfg!r}, OUTPUT_DXF)"
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / target.name
        png = path.with_suffix(".png")
        async with create_connected_server_and_client_session(mcp) as session:

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                body = result.content[0].text
                if result.isError:
                    raise RuntimeError(body)
                report = json.loads(body)
                if not report["ok"] or not report.get("passed", True):
                    raise RuntimeError(report.get("error") or report.get("warnings"))
                return report

            await call("cad_run_ezdxf_script", script=script, output_dxf=str(path))
            report = await call("cad_inspect_dxf", dxf_path=str(path))
            stats = readback(path, cfg, len(sheet.labels))
            await call("cad_render_dxf_preview", dxf_path=str(path), output_png=str(png), dpi=dpi)
        report.update(
            readback=stats,
            sha256=cfg["sha256"],
            page=cfg["page"],
            max_grid_error_pt=round(Grid(cfg).error, 5),
        )
        path.with_suffix(".json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        for item in path.parent.glob("*"):
            shutil.move(item, target.parent / item.name)
        print(json.dumps(stats, ensure_ascii=False), target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument(
        "--inventory", type=Path, help="Write numbered SHX annotations and path bounds (JSONL)"
    )
    parser.add_argument("--config", type=Path)
    parser.add_argument("--out", type=Path, help="Destination directory. Omit to inspect only.")
    parser.add_argument("--dpi", type=int, default=1150)
    args = parser.parse_args()
    pdf = args.pdf.resolve(strict=True)
    with pymupdf.open(pdf) as doc:
        if not 1 <= args.page <= len(doc):
            parser.error("页码超出范围")
        sheet = Sheet(doc[args.page - 1])
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    print(
        json.dumps(dict(sha256=digest, page=args.page, **sheet.summary()), ensure_ascii=False),
        flush=True,
    )
    if args.inventory:
        with args.inventory.open("x", encoding="utf-8") as f:
            for row in sheet.inventory():
                print(json.dumps(row, ensure_ascii=False), file=f)
    if not args.out:
        return
    cfg = json.loads((args.config or SAMPLE).read_text(encoding="utf-8"))
    if (cfg.get("sha256"), cfg.get("page")) != (digest, args.page):
        parser.error("配置与 PDF 内容或页码不符，请先检查页面并用 --config 指定该页配置")
    Grid(cfg)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out.resolve() / f"{pdf.stem}_p{args.page}_编辑版.dxf"
    for suffix in (".dxf", ".png", ".csv", ".json"):
        if target.with_suffix(suffix).exists():
            parser.error(f"已有输出 {target.with_suffix(suffix)}，请另选输出目录")
    asyncio.run(generate(pdf, cfg, sheet, target, args.dpi))


if __name__ == "__main__":
    main()
