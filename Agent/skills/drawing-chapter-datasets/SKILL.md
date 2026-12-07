---
name: drawing-chapter-datasets
description: 为 design_instruction_review 项目制作或更新图纸分章对照数据，包括从 OCR 原文核对的 golden_chapters，以及从 source_first 校审运行导出的 current_chapters。适用于分章样本制作、实际分章导出和两者的对照。
---

# 图纸分章数据

确定项目目录和用户要生成的数据。只要求制作、更新其中一种时，处理该目录即可。默认保存到项目的 `intermediates/golden_chapters/` 和 `intermediates/current_chapters/`，同一图纸使用相同的 `<图纸文件名去掉扩展名>_chapters.json` 文件名。

每份 UTF-8 JSON 是一个数组。每项只有 `section_number` 和 `source_text`。编号使用字符串，包括主章编号及直属小节编号。无可靠编号时使用 JSON `null`。`source_text` 保存对应原文，主章行只保存归属于主章的标题、前言或正文，小节正文各自保存。

## 制作 golden_chapters

1. 从用户指定的 OCR 原文读取全文。默认查看项目 `outputs/check_results/intermediates/*_ins.md`，通过左列行索引找边界。需要核对同一片段内部的标点或文字时，查看对应轮次的识别 JSON 或持久化来源快照。Markdown 表格的转义是排版，正文可还原，识别出来的 HTML 表格及其注释应完整保留。
2. 阅读仓库当前的 `src/design_instruction_review/resources/skills/read-design-description/SKILL.md` 及其阅读合同，结合用户指定的基准口径。按主章和直属小节切分。例如 `4.3.2` 归入 `4.3`，续页直接出现深层编号时保留可确认的直属小节。保留原文的跳号、OCR 重复和缺字。图签、印章和签署栏等可明确排除，归属不明的技术内容仍需保留。遇到只含表格的图纸，按适用口径处理无编号内容，方案号、图号及参数都不能充当章号。
3. 一个 OCR 片段含多个章或节时，在精确且唯一的原文短语处切开。章节次序优先以原文为准。有充分对应证据时，可以把 OCR 错排的整段内容归回所属小节，并汇报依据。无法确认的归属按当前阅读合同处理，在汇报中指出具体疑点。
4. 写出前检查每个技术原文区间只归属一次，边界之间没有漏字或重叠，表格、表注和引用清单完整。读回 JSON 核对字段、编号和原文。若曾调整阅读顺序，按来源区间核对覆盖，再检查输出的归属。

## 导出 current_chapters

使用随技能提供的 [export_current_chapters.py](scripts/export_current_chapters.py)。从技能目录运行以下命令，传入项目目录的实际路径。

```powershell
python scripts/export_current_chapters.py D:/path/to/project
```

默认选择最近一次执行报告标记为 `completed` 的 `source_first` 运行。用 `--run-id` 指定某次已完成运行，用 `--output-dir` 指定其他导出目录。脚本从该运行的 SQLite `run_materials` 最新提交版本读取冻结分章。主章编号只从已保存标题读取，直属小节原样使用已保存编号、正文和顺序。运行中明确标记为 `non_review` 的节点不进入导出。整图降级保留为当时实际使用的正文条目，错误拆分或编号也保留。持久化资料缺失时报告对应运行和路径。

汇报两个目录的位置、实际运行 ID 和各图条数。比较时以逐图编号、边界、原文覆盖和降级状态为依据。实际运行的表格可能已转为纯文本，比较对应表格内容时先区分格式差异和原文缺失。
