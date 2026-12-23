# 历史缺号的隔离核验

适用于旧版完整批次已有判定与待处理证据、部分 `pending` 尚未发号的情况。先跑常规 CLI 预检，保留原始失败原因。若用户只要求正常重导出，报告阻断即可。以下流程仅在授权的隔离区复现历史显示效果，不能让缺失的编号在原库生效。

## 分项目建立证据

1. 为用户指定的每个项目分别新建私有工作目录，记录代码版本、项目、批次、源根和相对路径清单及 SHA-256。拒绝链接、路径越界、身份冲突和正在变化的来源。复制完整相关历史、图纸、清单、模块四及运行库，不沿用原始绝对路径作为写入路径。旧结果单独只读留作对照，样本输出目录从空开始。不要在原项目或唯一的证据副本中运行任何写入操作。
2. 根据批次清单定位当前或归档的模块目录。核对批次目录名、模块四 `.run-id`、顶层、`review`、`stage_result` 和同批 `dispatch_manifest.json` 的运行身份以及项目 ID。对历史全量样本，四模块的归属都应匹配，不能混入后来独立运行的当前目录。核对 `review.failures`、待交付状态、全部图纸 JSON、所选范围和已登记旧文件。关联键用图纸 ID、源文件、来源 ID 和选区，结合选图记录、冻结坐标变换和原图摘要验证，名称只按同批次登记名核对。
3. 对模块四 `source_first.sqlite3` 和同批 `processing_review/source_first.sqlite3` 分别检查是否存在非空 WAL 或未完成日志。存在时停止。仅在稳定副本通过 `sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)` 打开，执行 `PRAGMA integrity_check`，验证 `source_first_heads` 指向的 `run_coverage`、`run_stage_identity`、`run_materials` 身份和内容摘要。两库的原有绑定、待处理证据和覆盖范围应相符，不一致时按项目停止。
4. 递归遍历章节叶节点的 `review_results`，按图统计五态。核验意见 ID 唯一、章节、依据和定位。逐条比对原有 `b4_result_binding` 的项目、批次、来源、选区、章节、意见和编号；对有 `b4_development_binding` 的库另核对批次、图纸、选区、章节、意见 ID 和定位。新版库可对已编号项使用只读 `SQLiteSourceFirstStore.read_numbered_result`，核对返回的实际意见和章节。编号只以来源库证据为准。旧输出即使已被写回过，也必须单列找不到原库绑定的临时编号，不能纳入已发号集合，不能据此推高水位。
5. 只对可一一对应的缺号 `pending` 继续。原 JSON 中该项尚无编号、展示标志或单独定位，章节本身有可验证的原始定位。将意见 ID、章节、阶段和原因同时对齐清单的 `pending`、`review_pending_evidence` 的运行 ID、条目 ID、pending ID、阶段、原因、状态，以及覆盖快照 `pending_item_ids`。检查全部证据和已绑定项无遗漏、重复或交叉来源。缺号的业务判定、定位不足、归属无法核实或表结构不兼容时停止，不猜测或修复原数据。

## 仅在临时工作副本复现

1. 从已核实的模块四库另复制一份独立发号库。旧库若无 `result_number_max`，只在两类原库绑定不相交、编号恰好连续覆盖 `B4-1` 到 `B4-N`、与原始已编号意见完全一致时，才在临时库用该 N 初始化水位。用事务追加同一 `run_coverage` 的下一 revision，保留原字段，用存储层的 `_canonical_json` 序列化和 SHA-256 计算内容摘要，校验旧 revision 后更新对应 head。禁止改动原 revision、证据副本或原库。无法满足条件即停止。
2. 使用 `design_instruction_review.drivers.persistence.sqlite_store.SQLiteSourceFirstStore` 打开独立发号库。按清单图纸及章节树顺序，每个缺号项调用 `store.commit_non_model_results(run_id, [state])`。从已核证据构造 `id/status/reason/stage/chapter_id/item_id/source_id/drawing_id/selected_area_id/subcheck_id`，检查返回的编号与原有编号不冲突、每次递增且只对应一项。禁止直接给意见拼接编号。
3. 在可丢弃的内存对象上调用 `processing_designreview.runtime.development_stage_export._bind_development_records(store, run_id, records)`，每个记录是 `(图纸树, 章节节点, 意见, 对应清单图纸)`。核对展示标志、编号及 `refined` 与章节已有位置相符。仅向单独工作副本保存这些树和本次清单，项目与运行路径重定向到副本，任何绝对路径都不得写回来源。
4. 对该历史全量副本在独立进程显式设置 `MODE=develop`，构造仅指向工作副本的 `SimpleNamespace(project_dir=project, run_dir=run, run_id=run.name)`。通过 `review_app.review_json_delivery.load_current_review(settings, local_file_input=False, code_results=())` 先投影，确认无失败、全图覆盖，再用 `review_app.development_full.write_current_candidates` 的相同参数写到空白样本目录。该调度入口可写清单，只允许用于可丢弃副本。样本保留同批次登记名，不能用于绕过正式 CLI 的拒绝。
5. 比对样本与内存投影的 JSON、五态计数、旧有业务意见及编号，记录每处差异。用工作台回读，重新核对两个原库、清单、原结果及证据副本哈希。将临时编号、意见 ID、证据来源及原库不可回查的限制写入样本目录之外的核验报告。不得将样本目录、临时发号库或修改后的清单复制回项目，也不得根据样本宣称原批次已修复。
