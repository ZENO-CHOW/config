"""Drawing functions invoked by OpenCAD's cad_run_ezdxf_script."""

import csv
import math
import re
from pathlib import Path

import ezdxf
import pymupdf
from ezdxf.enums import TextEntityAlignment
from ezdxf.fonts import fonts
from ezdxf.math import Vec3
from source import Grid, Sheet, bounds, center, dimensions, match
from text_angle import angle_from_bounds

WEIGHTS = {
    "S-BEAM-SE": 13,
    "S-BEAM_SE_CON": 13,
    "S-AXIS": 5,
    "辅助轴线": 5,
    "梁附加箍筋": 13,
    "S-WALL": 18,
    "S-COLS": 18,
    "WALL_HATCH": 5,
    "T_通用_层高表": 5,
    "L_梁_图名说明": 5,
}
MASK = "梁注文字遮罩"


def rotate(p, angle):
    t = math.radians(angle)
    c, s = math.cos(t), math.sin(t)
    return p[0] * c - p[1] * s, p[0] * s + p[1] * c


def geometry(space, stroke, transform, layer="0"):
    pts = [transform(p) for p in stroke.points]
    attr = {"layer": layer}
    if stroke.kind == "triangles":
        for i in range(0, len(pts), 3):
            space.add_solid(pts[i : i + 3], dxfattribs=attr)
    elif stroke.kind == "ellipse":
        box = bounds(pts)
        a, b = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
        if abs(a - b) < 0.01:
            space.add_circle(center(box), a, dxfattribs=attr)
        else:
            axis = (a, 0) if a > b else (0, b)
            space.add_ellipse(center(box), axis, min(a, b) / max(a, b), dxfattribs=attr)
    elif len(pts) == 2:
        if pts[0] != pts[1]:
            space.add_line(*pts, dxfattribs=attr)
    else:
        closed = pts[0] == pts[-1]
        space.add_lwpolyline(pts[:-1] if closed else pts, close=closed, dxfattribs=attr)


def fit(space, text, layer, angle, rect, cap=None):
    x, y, u, v = rect
    h = v - y
    if h <= 0 or u <= x:
        raise ValueError(f"文字范围为空 {text!r}，请核对笔画或避让参数")
    cn = not text.isascii()
    height = cap or h * (0.74 if cn else 0.97)
    base = y + 0.14 * h if cn else (y + v - height) / 2
    if not cn and (";" in text or "/" in text) and "(" not in text:
        base = v - height
    if text == "1" and (u - x) / h < 0.4:
        x -= h * 0.105
        u += h * 0.105
    entity = space.add_text(
        text, dxfattribs={"height": height, "layer": layer, "style": "CN" if cn else "Latin"}
    )
    entity.set_placement(
        rotate((x, base), angle), rotate((u, base), angle), align=TextEntityAlignment.FIT
    )
    return entity


def label_transform(full, adj, scale):
    left, right = adj.get("trim", [0, 0])
    width = full[2] - full[0]
    if width <= (left + right) * scale or width <= 0:
        raise ValueError("文字净宽不足，请核对 SHX 笔画和 trim")
    ratio = 1 - (left + right) * scale / width
    dy = adj.get("shift", 0) * scale
    dx = full[0] * (1 - ratio) + left * scale

    def adjusted(box):
        x, y, u, v = box
        return dx + x * ratio, y + dy, dx + u * ratio, v + dy

    return adjusted


class Drawing:
    def __init__(self, sheet, cfg):
        self.cfg, self.sheet = cfg, sheet
        self.grid = Grid(cfg)
        self.paths = sheet.strokes(cfg)
        self.groups = match(sheet.labels, self.paths, cfg)
        if not self.groups and not sheet.traces:
            raise ValueError("未找到 SHX 批注或原生文字，无法自动还原编辑版文字")
        self.doc = ezdxf.new("R2010")
        self.space = self.doc.modelspace()
        self.doc.header["$INSUNITS"] = 4
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$PDMODE"] = 1
        self.doc.appids.add("OPENCAD")
        fonts.font_manager.add_synonyms(
            {"LiberationSans-Regular.ttf": "arial.ttf", "NotoSerifCJK-Regular.ttc": "simsun.ttc"}
        )
        for style, font in [("Latin", "arial.ttf"), ("CN", "simsun.ttc")]:
            self.doc.styles.new(style, dxfattribs={"font": font})
        self.doc.styles.new("AxisDim", dxfattribs={"font": "arial.ttf", "width": 0.78})
        layers = {p.layer for p in self.paths} | {self.text_layer(t) for t in sheet.traces}
        self.mask_layers = set(cfg.get("mask_layers", []))
        if self.mask_layers:
            layers.add(MASK)
        for name in sorted(layers):
            layer = self.doc.layers.get(name) if name == "0" else self.doc.layers.add(name)
            layer.dxf.color = 7
            layer.dxf.lineweight = 7 if name in self.mask_layers else WEIGHTS.get(name, 9)

    def text_layer(self, trace):
        return trace.get("layer") or self.cfg.get("unlayered", "0")

    def extent(self, indices, angle):
        return bounds(rotate(self.grid.raw(p), -angle) for i in indices for p in self.paths[i].points)

    def draw_dimension(self, k, a, b, value, lines, glyphs):
        """Use measured definition points, preserving the plotted ticks in the anonymous block."""
        base = self.grid.xy(self.paths[lines[2]].points[0])
        angle = 90 * k
        scale = self.grid.scale
        size = min(6.24 * scale, value * 0.48)
        width = min(value * 0.82, size * 0.7 * len(glyphs))
        x = (a[k] + b[k]) / 2
        y = center(self.extent(glyphs, angle))[1]
        if k and value < 6 * scale:
            angle, size = 0, value * 0.72
            width, x, y = size * 2.25, base[0] - 6.68 * scale, x
        label = (x - width / 2, y - size / 2, x + width / 2, y + size / 2)
        override = self.space.add_linear_dim(
            base=base,
            p1=a,
            p2=b,
            angle=90 * k,
            dimstyle="Axis",
            dxfattribs={"layer": self.cfg["dim_layer"]},
        )
        override.render()
        dim = override.dimension
        block = dim.get_geometry_block()
        block.delete_all_entities()
        for i in lines:
            geometry(block, self.paths[i], self.grid.xy)
        fit(block, str(value), "0", angle, label)
        dim.dxf.text_midpoint = Vec3(rotate((x, y), angle))
        dim.dxf.dimtype |= 128  # user-positioned dimension text

    def draw_structure(self):
        scale = self.grid.scale
        self.doc.dimstyles.new(
            "Axis",
            dxfattribs={
                "dimtxt": 6.28 * scale,
                "dimtxsty": "AxisDim",
                "dimtad": 1,
                "dimdec": 0,
                "dimzin": 8,
                "dimexe": 2.67 * scale,
                "dimexo": 0,
                "dimdle": 2.67 * scale,
                "dimtsz": 1.87 * scale,
                "dimgap": 3.2 * scale,
                "dimlfac": 1,
                "dimtih": 0,
                "dimtoh": 0,
                "dimtmove": 2,
                "dimtix": 1,
            },
        )
        used = {i for group in self.groups for i in group}
        for dim in dimensions(self.paths, self.grid, self.cfg):
            ids = set(dim[-2] + dim[-1])
            if ids & used:
                raise ValueError("尺寸笔画与文字或其他尺寸重复，请核对图层")
            self.draw_dimension(*dim)
            used.update(ids)
        for i, path in enumerate(self.paths):
            if i in used:
                continue
            if path.layer == self.cfg.get("dim_layer"):
                raise ValueError(f"尺寸层仍有未识别路径 #{i + 1}")
            # Axis snapping must never distort the perimeter of a circular bubble.
            transform = self.grid.raw if path.kind == "ellipse" else self.grid.xy
            geometry(self.space, path, transform, path.layer)

    def bar(self, ids, name, layer, offset):
        """Keep special reinforcement glyphs independent of installed SHX fonts."""
        block = self.doc.blocks.new(name)
        x, y = center(self.extent(ids, 0))

        def local(p):
            u, v = self.grid.raw(p)
            return u - x, v - y

        for i in ids:
            geometry(block, self.paths[i], local)
        ref = self.space.add_blockref(name, (x + offset[0], y + offset[1]), dxfattribs={"layer": layer})
        ref.set_xdata("OPENCAD", [(1000, "%%132")])
        return ref

    def draw_labels(self, writer):
        masks = []
        for n, (group, (_, original)) in enumerate(zip(self.groups, self.sheet.labels), 1):
            layer = self.paths[group[0]].layer
            adj = self.cfg.get("adjust", {}).get(str(n), {})
            text = original.strip()
            if "replace" in adj:
                old, new = adj["replace"]
                if text.count(old) != 1:
                    raise ValueError(f"SHX #{n} 的修正依据不唯一")
                text = text.replace(old, new)
            if re.search(r"%%(?!132)", text):
                raise ValueError(f"SHX #{n} 的特殊符号需按原笔画适配")
            rect = self.extent(group, 0)
            cx, cy = center(rect)
            writer.writerow(
                [n, layer, text.replace("%%132", "[筋]"), original, round(cx, 1), round(cy, 1)]
            )
            angle = adj.get("angle", angle_from_bounds(text, rect))
            scale = self.grid.scale
            full = self.extent(group, angle)
            adjusted = label_transform(full, adj, scale)

            # Chinese and Latin text can share a label with multiple %%132 strokes.
            pieces = text.split("%%132")
            lens = [len(self.paths[i].points) for i in group]
            bars = [i for i in range(len(lens)) if lens[i : i + 4] == [2, 2, 21, 2]]
            if len(bars) != len(pieces) - 1:
                raise ValueError(f"SHX #{n} 钢筋符号数与笔画不一致，请放大核对")
            entities = []
            if layer in self.mask_layers:
                x, y, u, v = adjusted(full)
                pad = self.cfg.get("mask_padding", 0.36) * scale
                pts = [(x - pad, y - pad), (u + pad, y - pad), (u + pad, v + pad), (x - pad, v + pad)]
                mask = self.space.add_wipeout([rotate(p, angle) for p in pts])
                mask.dxf.layer = MASK
                masks.append(mask)
                entities.append(mask)
            start = 0
            for index, (part, stop) in enumerate(zip(pieces, bars + [len(group)]), 1):
                if part:
                    sub = adjusted(self.extent(group[start:stop], angle))
                    cap = adj.get("cap", self.cfg.get("cap", 0) if layer in self.mask_layers else 0)
                    e = fit(
                        self.space,
                        part,
                        layer,
                        angle,
                        sub,
                        cap * scale * (1 if part.isascii() else 0.86),
                    )
                    if len(text.encode()) <= 255:
                        e.set_xdata("OPENCAD", [(1000, text)])
                    entities.append(e)
                if index <= len(bars):
                    ids = group[stop : stop + 4]
                    box = self.extent(ids, angle)
                    ox, oy = center(box)
                    nx, ny = center(adjusted(box))
                    entities.append(
                        self.bar(ids, f"BAR_{n:03d}_{index}", layer, rotate((nx - ox, ny - oy), angle))
                    )
                start = stop + 4
            if len(entities) > 1:
                self.doc.groups.new().extend(entities)
        # Keep every mask behind all lettering, including adjacent crossing labels.
        if masks:
            first = masks[0].dxf.handle
            self.space.set_redraw_order({e.dxf.handle: first for e in masks})

    def draw_fonts(self):
        for trace in self.sheet.traces:
            chars = trace["chars"]
            text = "".join(chr(ch[0]) for ch in chars)
            if not text.strip():
                continue
            if trace["dir"] != (1.0, 0.0) or "\ufffd" in text:
                raise ValueError("有旋转或无法解码的 TrueType 文字，请先核对字形及基线")
            start = chars[0][2]
            end = (chars[-1][3][2], start[1])
            h = trace["size"] * self.grid.scale * (0.715 if text.isascii() else 0.74)
            e = self.space.add_text(
                text,
                dxfattribs={
                    "layer": self.text_layer(trace),
                    "style": "Latin" if text.isascii() else "CN",
                    "height": h,
                },
            )
            e.set_placement(self.grid.raw(start), self.grid.raw(end), align=TextEntityAlignment.FIT)

    def save(self, output):
        self.draw_structure()
        with Path(output).with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "序号",
                    "图层",
                    "文字转写（[筋]代表原图钢筋符号）",
                    "PDF原始SHX批注",
                    "原图中心X近似值(mm)",
                    "原图中心Y近似值(mm)",
                ]
            )
            self.draw_labels(writer)
        self.draw_fonts()
        rect = bounds(self.grid.raw(p) for s in self.paths for p in s.points)
        self.space.dxf.extmin, self.space.dxf.extmax = Vec3(rect[:2]), Vec3(rect[2:])
        self.doc.set_modelspace_vport(height=(rect[3] - rect[1]) * 1.09, center=center(rect))
        self.doc.saveas(output)


def rebuild(pdf, cfg, output):
    with pymupdf.open(pdf) as document:
        sheet = Sheet(document[cfg["page"] - 1])
    Drawing(sheet, cfg).save(output)
