---
name: taskqueue-project-download
description: Download TaskQueue project files only when the user explicitly invokes this skill or directly asks to use this skill. Do not invoke implicitly for ordinary download requests.
---

# TaskQueue 项目文件下载

仅在用户明确调用本技能（例如 `$taskqueue-project-download`）或直接要求使用本技能时运行。普通的项目文件下载请求不得自动触发本技能。

用于把 TaskQueue 项目的配置和文件映射下载到用户指定的本地目录。操作会访问项目 API 和文件存储，并写入本地文件。

## 每次运行前必须确认

开始任何登录、API 请求、目录创建或文件写入前，先检查仓库的 `app_config.py`，读取当前 `IS_TEST`（或该文件实际使用的同义配置项）值，并向用户一次性复述、确认以下三项：

1. 项目 ID：单个 ID 或完整 ID 列表。
2. `app_config.py` 中当前检测到的 `IS_TEST` 值：`true` 或 `false`，以及本次是否按该值连接对应环境。
3. 本地下载目录：给出绝对路径。相对路径先相对于仓库根目录解析并展示解析结果。

用户已在请求中给出其中某项时，也要把检测/解析结果列出来，等待用户明确确认这三项；不能把用户未回复、含糊回复或旧对话中的确认当作本次确认。用户更正任一项后，复述最终三项并再次等待确认。确认前只可读取配置和检查目录，不得联网、登录、创建目录或下载文件。

## 执行

1. 确认仓库根目录，并检查 `app_config.py`、`task_result.py` 和相关 API/模型定义。以当前 `app_config.py` 的 `IS_TEST` 为环境依据；不要凭旧会话或默认值选择生产/测试 API。
2. 检查 `task_result.py` 的实际行为。当前 Windows 分支可能把项目 ID 写死，并在处理一项后退出；不要在未调整任务输入的情况下直接运行它来处理多项目。优先复用其 `Api`、配置模型、项目配置保存和下载逻辑，用临时运行器或合适的 CLI 调用完整 ID 列表。不要为本次下载改写无关业务代码。
3. 先确认所选 Python 环境能导入所需依赖。优先使用仓库/用户指定的环境；不要因缺包就擅自安装整份 `requirements.txt`。
4. 将各项目保存为 `{owner_id}_{project_id}` 子目录，放在用户确认的本地下载目录下，并保留 `project_config.json` 与远端配置指定的目录结构。不要清空、改名或递归删除已有目录。对已有的非空目标文件先检查并跳过；缺失或空文件再下载。不得把凭据打印到终端或写进报告。
5. 遵循当前 `task_result.py` 对文件映射的过滤规则；它目前会跳过 `.gz` 文件。最终报告明确说明跳过的文件类型，不要把跳过项算作已下载。
6. 对每个项目核对配置文件和未过滤的文件映射：目标文件存在且非空才算完成。报告成功/失败项目、缺失文件和输出目录。出现 API、权限或下载失败时保留已完成文件，报告具体失败项；不要通过删除目录后重跑来恢复。

除非用户另外要求，不运行测试，也不修改 `app_config.py` 或 `task_result.py` 的项目配置来切换环境。
