---
name: review-coordinate-datasets
description: 为 design_instruction_review 项目逐条核对和修正校审结果的图纸坐标，制作或更新 coordinate_golden_data 分图结果与坐标标注索引。适用于坐标框偏小、过大、错页、原文与框选范围不一致，以及根据已验证的定位回放结果同步标注数据。纯分章、修改定位算法或重新校审按各自任务处理。
---

# 修正项目校审结果坐标

以用户指定的项目、图纸、意见和结果轮次为范围。默认将修正后的标注保存到 `<project>/intermediates/coordinate_golden_data/`。用分图 `*_instruction.json` 保存前端格式，在 `坐标标注索引.json` 记录来源、预期坐标、补充区域和人工备注。项目的 `outputs/check_results/` 和历史轮次用于追溯。用户指定发布目标时按该目标交付。

## 逐条核对

1. 从索引取 `original_result`、`original_pdf`、`result_id` 和 `row_index`。索引可用时，以分图文件和意见 ID 定位，再核对行号、意见文本和设计原文。历史前端文件可能没有 `id`，可从配套 `intermediates/*_intermediate.json` 读取业务记录。意见标题可能重复。
2. 同时核对展示的 `design_original_text`、业务记录的 `source_item.source_spans`、已有 OCR 以及原 PDF。优先复用对应轮次的 `recognize_results/*_ins.json` 或 `*_ins.md`。版面和行框有疑问时，按 PDF 显示坐标渲染对应页或裁剪区，将核对框叠到图上。
3. 主框覆盖该条展示的**完整设计说明原文**在主图纸、主页上的范围，包括该范围内的标题、续文、表格和表注。用来源相同的行或表格框合成主框。同页同源的同一段原文应得到同一主框。多页区域分别记录页码和范围。缺项意见可采用已核对的相关原文作上下文，并沿用 `context_anchor` 语义。
4. 主框过大时追踪造成扩张的具体 OCR 块。页顶图名、图签或远处备注混入 `source_text` 时，先核实分章和来源归属。若任务只授权修正坐标，记录该条为何需要先修原文。若原文范围允许修正，核对被移除的片段是否属于判定引用；引用发生变化时按新原文重新核验判定。原文与坐标应同步交付。

批量验证当前定位代码时，可以对结果副本调用 `SharedRecognitionData.locate_results()`。使用同轮识别数据，逐条对照回放后的原文和坐标，再将经核对的范围纳入标注。

## 同步和验证

- 使用 PDF 显示点、左上原点、从零起的 `page_index`。矩形点序为左上、右上、右下、左下。分图 `coords` 等于索引 `expected_coords` 和 `regions[0].coords`，`text_position_coord` 取右上点。其余区域按来源页分别保存；可为每个区域提供实际重叠的 OCR 行文。
- 已有索引且只更新同主页坐标时，使用 [apply_coordinate_corrections.py](scripts/apply_coordinate_corrections.py)。工具按分图和 `result_id` 查找，核对修改前坐标、原文摘要、页码和原图边界。涉及改原文或换主页时，先按授权在副本上同步来源和展示字段，并验证消费方能使用正确页码。
- 首次建标注时，从核对过的轮次保存分图副本。索引顶层记录 `project`、`review_run_ids`、坐标约定及 `sources`，分图项记录 `drawing`、`original_pdf`、`original_result`、原结果 SHA-256、`coordinate_dataset` 和 `rows`。每条索引记录包含 `result_id`、`row_index`、`opinion`、`page_index`、`original_coords`、`expected_coords`、`regions` 和 `annotation_type`。文件路径使用相对项目路径，`coordinate_dataset` 使用分图文件名。
- 审阅变更后，再使用 `--apply` 写入。工具会备份涉及的原文件，写入后读回校验。手工改动时也应先在副本上校验，再同步分图与索引。保留 `original_coords`、原结果和原图路径、既有意见身份、判定和备注。汇报逐图行数、修正数、待确认项以及实际结果路径。

## 同步工具输入

用项目的 Python 环境运行，确保可导入 `fitz`。先预览，再在要落盘时对同一命令追加 `--apply`。

```powershell
python <skill>/scripts/apply_coordinate_corrections.py <project> <corrections.json>
```

`corrections.json` 由核对记录生成。下面是一条修正。`design_original_sha256` 是当前分图中 `design_original_text` 按 UTF-8 编码后的 SHA-256，可用 `hashlib.sha256(text.encode("utf-8")).hexdigest()` 计算。`regions` 首项使用索引已有的主页；追加区域使用各自的页码。每条记录自行列全本次确认的区域。

```json
{
  "corrections": [
    {
      "coordinate_dataset": "J-01_instruction.json",
      "result_id": "example-result-id",
      "before_coords": [[20, 40], [100, 40], [100, 60], [20, 60]],
      "design_original_sha256": "<当前展示原文的 SHA-256>",
      "regions": [
        {"role": "design_source", "page_index": 0, "coords": [[20, 40], [180, 40], [180, 120], [20, 120]]}
      ]
    }
  ]
}
```
