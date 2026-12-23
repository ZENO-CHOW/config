---
name: republish-check-results
description: 用户要求单独重新导出、重新生成或预检一个或多个指定项目的 outputs/check_results 时使用。基于已有模块四批次做本地交付和工作台回读，支持指定历史批次、开发或生产展示模式。需要重跑校审、修改判定或上传时不适用。
---

# 单独重导出校审结果

从仓库根目录运行 `tools/republish_check_results.py`。只处理用户指定的 `projects/` 下单段目录名。只要求查看、验证或试跑时止于预检。已授权导出时，仅替换对应项目的 `outputs/check_results/`，整批覆盖、不备份。脚本复用项目运行锁和交付锁，必要时创建同步锁。禁止清空旧目录、补号补定位、改清单或数据库、启动识别或校审、调用模型或上传。

## 确定范围与模式

- 默认使用 `config.yaml` 中 `paths.run_output_subdir` 下的 `review/.run-id`，缺省根为 `intermediates/review_runs`。按该 ID 的 `manifest.json` 核验项目、批次和图纸。当前批次损坏时停止，禁止按目录时间或排序猜测旧批次。
- `--run-id` 填批次 ID，归档文件由所属清单定位。历史输出按同批 `review.drawings[].output_filename` 核对。新文件按原选区输出名仅去掉末尾一个 PDF、DWG、DXF 扩展名，再加 `_instruction.json`。不要对已处理的名称重复去扩展名。新旧别名冲突、来源不明、夹杂 A、人工意见或附加文件时保留原目录。
- 默认 `develop` 展示 B 路线五态，`compliant`、`inconsistent`、`uncertain`、`pending`、`not_required` 分别对应 JSON 的 `true`、`false`、`null`、`"pending"`、`"not_required"`。用户明确要求 `product` 时仅过滤后两项，保留存疑。正常空树和全滤可写 `[]`。完整产出的 `partial` 可以导出，即使已判数为零，也要按实际状态报告。

## 执行

以下为 Bash 示例，用明确指定的项目名和批次替换示例值。先记录原结果文件名及摘要、批次标记、清单和模块四源文件摘要。预检不写文件，也不试探文件系统的交换能力。

```bash
project='示例项目'
python tools/republish_check_results.py --project "$project" --dry-run
```

核对预检输出的批次、图纸、原始数、pending、过滤、缺号和拟输出数。预检成功且用户已授权时，使用相同参数去掉 `--dry-run`。可用预检确认的批次 ID 固定选择。以下两种示例按需求选其一。

```bash
python tools/republish_check_results.py --project "$project"
```

```bash
run_id='指定批次ID'
python tools/republish_check_results.py --project "$project" --run-id "$run_id" --mode product --dry-run &&
python tools/republish_check_results.py --project "$project" --run-id "$run_id" --mode product
```

多项目只对明确的名单逐个执行上述流程，不扫描全部目录。可先分项目预检，再逐个发布和回读。每个项目独立记录成功、拒绝和原因，某项目失败时禁止对它继续发布。各项目批次独立，不共用同一批次 ID。

```bash
for project in '项目甲' '项目乙'; do
    python tools/republish_check_results.py --project "$project" --dry-run ||
        printf '预检失败，跳过 %s\n' "$project" >&2
done
```

## 验收

- 对照执行前后的批次、清单、模块四 JSON 和数据库摘要。用 `sha256sum` 复核原文件和文件集合；同步锁除外，只有目标结果目录可以变化。核对每图数组条数、意见 ID、B4 编号、选区、页码和定位，确认无旧名残留。检查退出码和提交状态，Linux 不支持原子交换时不得改用逐文件覆盖。若提示“已提交”，先核实新目录并报告残留，避免误重试。
- 用工作台公开结果入口回读，逐文件与预检计数对照。合法空数组不会产生工作台意见，需单独核对磁盘上的文件。没有工作台依赖或图纸时如实报告未验证项。

```bash
PYTHONPATH=src python -B - "$project" <<'PY'
from collections import Counter
from pathlib import Path
import sys
from local_review_web.project import open_project, PUBLISHED
view = open_project(str(Path('projects', sys.argv[1]).resolve()), PUBLISHED)
print(view.source, len(view.opinions))
print(Counter((r['source_file'], r['verdict']) for r in view.opinions))
PY
```

- 预检发现应交付的意见缺号、缺必要定位或已存在疑似临时编号时，报告具体项目、图纸及原因。不得将工作台可见、旧文件中的 `B4-*` 或编号连续视为原库绑定证据。仅在用户要求历史恢复核验时阅读[历史缺号的隔离核验](references/historical-recovery.md)，该流程的样本只供核验，不能写回项目。
