---
name: cad-pdf-to-editable-dxf
description: 将 AutoCAD 导出的矢量 PDF，尤其是梁配筋平面图，重建为可修改文字、可量取尺寸的分层 DXF。用于“PDF 转 CAD”“按 PDF 重绘编辑版”“提取 SHX 配筋标注并出图”等任务。通过 OpenCAD MCP 生成、质检并渲染实际 DXF。扫描件和仅有像素的图纸需另行识别。
---

# 配筋图 PDF 转可编辑 DXF

默认交付编辑版。保留图框、说明、层高表、轴网、墙柱和梁线的相对位置。将可识别的文字写成原生 `TEXT`，把字库专用钢筋符号按原始笔画做成图块，将能核对的轴网尺寸写成 `DIMENSION`。

## 先检查源文件

从 OpenCAD 仓库根目录执行。以下命令中的 `图纸.pdf` 换成实际文件路径。使用装有项目依赖及 PyMuPDF 的 Python。单独准备 2D 环境时可用 `python -m pip install -r skills/cad-pdf-to-editable-dxf/scripts/requirements.txt`。

```bash
python skills/cad-pdf-to-editable-dxf/scripts/convert.py "图纸.pdf" --page 1
```

查看页码、图幅、旋转、图像、路径、图层、原生文字和 SHX 批注数量。放大 PDF 核对图名、轴线总长与分跨、不同方向标注、钢筋符号及说明。识别数据优先取自矢量路径、实际文字和 `AutoCAD SHX Text` 批注。渲染图用于核对。

- 原始《二层梁配筋平面图》可直接执行下方生成命令。脚本仅在文件 SHA-256 与页码都匹配时自动使用[该页配置](references/second-floor.json)。文件改名不影响识别。
- 其他图纸先按[新图校准与笔画匹配](references/calibration.md)建立本页 JSON，用 `--config` 指定。由执行技能的助手读取图面、建立配置并复核。缺失关键尺寸或符号无法判读时，指出具体位置及不确定项。
- 仅有扫描图时说明需要 OCR 和几何重建。遇到旋转页、图像混排、其他字形编码或不支持的复合路径，先核查对应内容，按需适配提取步骤，避免遗漏线条、印章或配筋信息。

## 生成编辑版

```bash
python skills/cad-pdf-to-editable-dxf/scripts/convert.py "二层梁配筋平面图.pdf" --out "output/二层梁复核"
```

脚本在本地通过 MCP 内存会话调用本仓库 `server/server.py`，依次使用 `cad_run_ezdxf_script`、`cad_inspect_dxf`、`cad_render_dxf_preview`。无需修改项目的 MCP 路径配置。默认按 1150 dpi 输出预览。试排时可用 `--dpi 300`。已有同名成果时选择新的输出目录。

每页输出同名 DXF、PNG、CSV、JSON。DXF 是 R2010 毫米模型。CSV 记录 SHX 批注原文、转写、图层和原图文字中心近似坐标，`[筋]` 表示单独保留的钢筋字形。JSON 记录源文件摘要、校准残差、MCP 质检和 DXF 回读结果。

## 复核并交付

1. 核对 JSON 的 `passed`、单位、分层和实体计数。回读尺寸值应与已核对的标注一致。核查两向总尺寸及短分跨，避免仅按标题比例换算。
2. 查看 MCP 从 DXF 渲染的 PNG，放大检查密集梁号、斜梁、纵筋分排、箍筋间距、标高正负号、标题栏和中文说明。逐项对照 CSV 与 PDF，确认没有保留双份文字、误删引线或用普通直径号替代钢筋级别符号。
3. 文字冲突时调整本页 `adjust` 并重新生成。遮罩放在可关闭的 `梁注文字遮罩` 层，保留下方原有几何。用原生尺寸对象保留测量点，避免为对齐文字移动轴线。
4. 提供编辑版文件和预览，说明原点、单位、手工校正和仍需复核的内容。区分图形重建、尺寸核对与结构设计审查。标注、钢筋符号和梁几何没有自动联动关系。
