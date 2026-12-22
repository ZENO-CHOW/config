"""研究 SHX 文字的高宽判向规则，只需 Python 标准库。

直接运行查看二层梁图样本，或输入文字、宽度、高度：
    python text_angle.py
    python text_angle.py "XL2 240x800" 242.48 1625.53

宽高取整条文字的笔画外接框，边与 X、Y 轴平行。单位相同即可。
本规则只判断横排或竖排，不能识别斜角和阅读方向。
"""

import argparse
import math


def infer_text_angle(text: str, width: float, height: float) -> int:
    """返回默认角度（度）。配置中的人工角度由调用方另行处理。"""
    # 原流程按去掉首尾空白后的字符串长度判断，内部空格和 %%132 编码也计入。
    multiple_chars = len(text.strip()) > 1
    taller_than_wide = height > width

    # 单字轴号即使字形偏高也保持正立。等宽高时同样返回 0°。
    if multiple_chars and taller_than_wide:
        return 90
    return 0


def angle_from_bounds(text: str, rect: tuple[float, float, float, float]) -> int:
    """从所有笔画顶点的 (最小X, 最小Y, 最大X, 最大Y) 计算宽高。"""
    x_min, y_min, x_max, y_max = rect
    width = x_max - x_min
    height = y_max - y_min
    return infer_text_angle(text, width, height)


def explain(text: str, width: float, height: float) -> None:
    angle = infer_text_angle(text, width, height)
    print(f"{text!r}  宽={width:g}  高={height:g}")
    print(f"  字符数 > 1 → {len(text.strip()) > 1}，高 > 宽 → {height > width}，默认角度 → {angle}°")


def main() -> None:
    parser = argparse.ArgumentParser(description="用文字的笔画外接框判断横排或竖排")
    parser.add_argument("text", nargs="?", help="含空格时请加引号")
    parser.add_argument("width", nargs="?", type=float, help="外接框宽度")
    parser.add_argument("height", nargs="?", type=float, help="外接框高度")
    args = parser.parse_args()
    if args.text is not None:
        if not args.text.strip() or not all(
            v is not None and math.isfinite(v) and v >= 0 for v in (args.width, args.height)
        ):
            parser.error("请输入非空文字和两个非负有限数，顺序为文字、宽度、高度")
        explain(args.text, args.width, args.height)
        return

    # 来自二层梁图的第 88、71、1、346 条 SHX 批注，宽高取到 0.01 mm。
    explain("XL1 240x600", 1621.03, 242.48)
    explain("XL2 240x800", 242.48, 1625.53)
    explain("A", 363.72, 426.59)
    explain("KL8a(2) 240x650", 2267.65, 570.28)
    print("最后一条是斜梁。高宽规则给出 0°，编辑版另外使用配置指定的 8.530766°。")


if __name__ == "__main__":
    main()
