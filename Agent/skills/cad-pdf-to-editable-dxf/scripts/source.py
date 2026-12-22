"""Extract unrotated PDF points, map SHX strokes and calibrate in millimetres."""

import itertools
from collections import Counter
from dataclasses import dataclass
from math import isfinite
from statistics import mean


def point(p):
    # MuPDF returns floats, sometimes 0.0001 pt off a shared vertex.
    return round(p[0], 3), round(p[1], 3)


def bounds(points):
    x, y = zip(*points)
    return min(x), min(y), max(x), max(y)


def center(rect):
    x, y, u, v = rect
    return (x + u) / 2, (y + v) / 2


@dataclass
class Stroke:
    layer: str
    kind: str
    points: list

    @property
    def rect(self):
        return bounds(self.points)


def extract(path, fallback):
    """Keep one record per paint operator, including the plotted tick pairs."""
    layer = path.get("layer") or fallback
    items = path["items"]
    if path["type"] in ("f", "fs"):
        # AutoCAD emits a mesh of closed triangles for solid strokes.
        if (
            len(items) % 3
            or any(item[0] != "l" for item in items)
            or any(items[i][1] != items[i + 2][2] for i in range(0, len(items), 3))
        ):
            raise ValueError(f"{layer} 含非三角网填充，需先适配填充边界")
        return Stroke(layer, "triangles", [point(i[1]) for i in items])
    segments = []
    for item in items:
        if item[0] in ("qu", "re"):
            q = item[1]
            pts = [q.ul, q.ur, q.lr, q.ll, q.ul] if item[0] == "qu" else [q.tl, q.tr, q.br, q.bl, q.tl]
            segments.extend(("l", a, b) for a, b in itertools.pairwise(pts))
        else:
            segments.append(item)
    items = segments
    if any(a[-1] != b[1] for a, b in itertools.pairwise(items)):
        raise ValueError(f"{layer} 含复合路径，需先按子路径拆分")
    pts = [point(items[0][1])] + [point(i[-1]) for i in items]
    if path["closePath"] and pts[-1] != pts[0]:
        pts.append(pts[0])
    if all(i[0] == "l" for i in items):
        return Stroke(layer, "line", pts)
    if len(items) == 4 and all(i[0] == "c" for i in items) and pts[0] == pts[-1]:
        x, y, u, v = bounds(pts)
        cx, cy = point(center((x, y, u, v)))
        if set(pts) == {(x, cy), (u, cy), (cx, y), (cx, v)}:
            return Stroke(layer, "ellipse", pts)
    raise ValueError(f"{layer} 含未识别的曲线，需先适配曲线类型")


class Sheet:
    def __init__(self, page):
        self.size = list(page.rect)[2:]
        self.rotation = page.rotation
        self.images = len(page.get_image_info())
        self.paths = page.get_drawings()
        self.traces = [t for t in page.get_texttrace() if t["type"] != 3 and t["chars"]]
        self.labels = [
            (tuple(a.rect), a.info["content"])
            for a in page.annots()
            if a.info["title"] == "AutoCAD SHX Text"
        ]

    def summary(self):
        return {
            "size_pt": self.size,
            "rotation": self.rotation,
            "images": self.images,
            "paths": len(self.paths),
            "text_runs": len(self.traces),
            "shx": len(self.labels),
            "layers": Counter(p.get("layer") or "" for p in self.paths),
        }

    def inventory(self):
        for n, (rect, text) in enumerate(self.labels, 1):
            yield {"shx": n, "rect": rect, "text": text}
        for n, path in enumerate(self.paths, 1):
            endpoints = {}
            if len(path["items"]) == 1 and path["items"][0][0] == "l":
                endpoints["line"] = list(map(point, path["items"][0][1:]))
            yield dict(
                path=n,
                layer=path.get("layer"),
                kind=path["type"],
                rect=[round(v, 3) for v in path["rect"]],
                segments=len(path["items"]),
                **endpoints,
            )

    def strokes(self, cfg):
        if self.rotation or self.images or not self.paths:
            raise ValueError("仅支持无页面旋转、无栅格图像的矢量页，请先检查页面内容")
        return [extract(p, cfg.get("unlayered", "0")) for p in self.paths]


class Grid:
    """Fit one uniform scale, keeping exact coordinates at dimensioned axes."""

    def __init__(self, cfg):
        self.axes = [{round(float(p), 3): float(v) for p, v in cfg[k].items()} for k in ("x", "y")]
        offsets, slopes, squares = [], [], []
        for sign, axis in zip((1, -1), self.axes):
            if len(axis) < 2 or len(set(axis.values())) < 2:
                raise ValueError("X、Y 各需至少两个不同的轴线坐标")
            p0, v0 = mean(axis), mean(axis.values())
            offsets.append((p0, v0))
            slopes.append(sign * sum((p - p0) * (v - v0) for p, v in axis.items()))
            squares.append(sum((p - p0) ** 2 for p in axis))
        self.scale = sum(slopes) / sum(squares)
        if not isfinite(self.scale) or min(slopes) <= 0:
            raise ValueError("请检查坐标轴方向和单位")
        self.offset = [v - sign * p * self.scale for (p, v), sign in zip(offsets, (1, -1))]
        self.error = max(
            abs(self.raw((p, p))[i] - v) / self.scale
            for i, axis in enumerate(self.axes)
            for p, v in axis.items()
        )
        if self.error > cfg.get("tolerance_pt", 0.1):
            raise ValueError(f"轴网最大残差 {self.error:.3f} pt，检查比例、分跨和基准点")

    def raw(self, p):
        return self.offset[0] + p[0] * self.scale, self.offset[1] - p[1] * self.scale

    def xy(self, p):
        x, y = self.raw(p)
        return self.axes[0].get(p[0], x), self.axes[1].get(p[1], y)


def contains(outer, inner):
    a, b, c, d = outer
    x, y, u, v = inner
    return a <= x and b <= y and c >= u and d >= v


def match(labels, strokes, cfg):
    """Use plotting order to disambiguate overlapping SHX annotation rectangles."""
    layers = set(cfg.get("shx_layers", []))
    groups = [[] for _ in labels]
    if not labels:
        return groups
    last = 0
    for i, stroke in enumerate(strokes, 1):
        if stroke.layer not in layers or stroke.kind == "triangles" or i in cfg.get("keep_paths", []):
            continue
        box = stroke.rect
        if contains(labels[last][0], box):
            j = last
        elif last + 1 < len(labels) and contains(labels[last + 1][0], box):
            j = last + 1
        else:
            hits = [j for j, (rect, _) in enumerate(labels) if contains(rect, box)]
            if not hits:
                continue  # leaders, table borders and other non-text strokes
            j = min(hits, key=lambda k: abs(k - last))
        groups[j].append(i - 1)
        last = j
    for n, group in enumerate(groups, 1):
        if not group or len({strokes[i].layer for i in group}) > 1:
            raise ValueError(f"SHX #{n} 缺少笔画或跨层，请核查 shx_layers 和 keep_paths")
    return groups


def dimensions(paths, grid, cfg):
    """Recognize a pair of extension lines followed by the dimension and two ticks."""
    layer = cfg.get("dim_layer")
    if not layer:
        return

    def extension(i):
        s = paths[i]
        if s.layer != layer or s.kind != "line" or len(s.points) != 2:
            return None
        a, b = s.points
        for k in (0, 1):
            if a[k] == b[k] and a[k] in grid.axes[k] and a[1 - k] != b[1 - k]:
                return k, a[1 - k], b[1 - k]
        return None

    starts = [
        i for i in range(len(paths) - 1) if extension(i) is not None and extension(i) == extension(i + 1)
    ]
    expected = cfg.get("dim_values", [])
    if not starts or len(starts) != len(expected):
        raise ValueError(f"{layer} 检出 {len(starts)} 对尺寸界线，请核对 dim_values")
    for start, end, value in zip(starts, starts[1:] + [len(paths)], expected):
        k = extension(start)[0]
        a, b = [grid.xy(s.points[0]) for s in paths[start : start + 2]]
        ticks = next((i for i in range(start + 3, end) if paths[i].kind == "triangles"), end)
        if (
            abs(abs(a[k] - b[k]) - value) > 0.001
            or ticks + 1 >= end
            or paths[ticks + 1].kind != "triangles"
        ):
            raise ValueError(f"路径 #{start + 1} 的实测尺寸或斜线标记不匹配")
        if ticks == start + 4 or any(paths[i].layer != layer for i in range(start, ticks)):
            raise ValueError(f"路径 #{start + 1} 含未识别的尺寸线结构")
        line_ids = [start, start + 1, start + 2, ticks, ticks + 1]
        if ticks > start + 3:  # short spans split the dimension line around the label
            line_ids.extend([start + 3, ticks - 1])
        glyphs = [i for i in range(start, end) if paths[i].layer == layer and i not in line_ids]
        if len(glyphs) != len(str(value)):
            raise ValueError(f"路径 #{start + 1} 的尺寸数字笔画数异常，需复核")
        yield k, a, b, value, line_ids, glyphs
