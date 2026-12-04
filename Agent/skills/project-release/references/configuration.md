# 发布配置

`configs/` 与发布主技能及五个子技能同级。每个「项目 + 客户」组合可以有一份独立配置。新建时复制[基础配置](../../configs/base.json)到该组合的路径，再按需求修改副本。移动这组技能时保留同级目录结构。

```text
release/skills/
├── configs/
│   ├── base.json
│   └── <项目标识>/
│       └── <客户标识>.json
├── project-release/
├── release-copy-project/
├── release-obfuscate-names/
├── release-compile-so/
├── release-encrypt-so/
└── release-package-project/
```

执行任何发布步骤前，先确认这次发布的是哪个项目、交付给哪个客户。主技能确认后，把选定的配置传给本轮各个子技能。单独执行任一子技能时，先确认这两项再选择配置。项目及客户标识使用小写字母、数字和连字符。

用主技能内的 `scripts/resolve_config.py --project <项目标识> --customer <客户标识>` 读取基础配置。用户确认使用专用配置时，追加 `--config project-customer` 读取组合文件。两项标识均必填。若明确选择的专用文件缺失，先核实文件位置或按已确认规则创建。

用户尚未确认专用配置时，可用基础配置发布。各步骤使用本轮选定的配置，配置来源和本轮覆盖值按[发布产物和日志](release-output.md)记录。专用文件是独立的配置，基础配置后续的修改只作用于使用基础配置的发布或以后从它复制的新配置。本次明确指定的参数优先。测试项目地址和本轮输入、输出目录执行时确认。

## 可配置的字段

| 配置段 | 可保存的设置 |
| --- | --- |
| `test` | `entrypoint` 是产物内的入口，`args` 是逐项传递的参数，`{test_project}` 替换为这次确认的地址。对应阶段的 `test` 对象可以按字段覆盖这份通用测试设置。 |
| `copy` | `edition` 选用内置规则，`file_rules` 添加或覆盖文件规则。 |
| `obfuscate` | `keep` 按名称保留，`keep_paths` 按相对路径保留，目录内的名称也会保留。`exts`、`scan_text`、`exclude` 对应混淆脚本选项，使用连字符传给命令行。 |
| `compile` | `copy_exts`、`exclude_dirs`、`exclude_init` 对应编译脚本的同名选项，使用连字符传给命令行。 |
| `encrypt` | `enabled` 可作为主技能确认是否选中加密步骤时的参考，`ax` 对应 AxProtector 路径。 |
| `package` | `format`、`archive_name` 指定归档格式和文件名。`root_name` 可指定包内顶层目录名，省略时沿用待打包目录名。 |

复制、混淆、编译和加密可用 `output_name` 指定本步输出目录名。目录名和归档文件名的取值规则见[发布产物和日志](release-output.md)。

五个步骤均可单独设置 `edition` 和 `file_rules`。步骤 1 把规则应用于项目源目录。步骤 2 至 4 配置这些字段时，先按规则从该步输入生成独立的工作副本，再对副本执行该步。混淆、编译的工具选项继续影响该步操作，例如 `compile.copy_exts` 决定编译输出中会直接复制哪些后缀的资源。准备工作副本时，使用复制子技能中的工具，传入 `--config <本轮选定的配置> --step <配置段> --src <输入目录> --dest <新目录>`。实际运行测试在该步最终产物上执行一次。步骤 5 的文件规则用于筛选已确定的打包文件夹内的归档内容。

## 文件规则

- `dirs` 和 `files` 按目录名或文件名排除，支持通配符。`dir_paths` 和 `file_paths` 按当前步骤输入根目录下的相对路径精确排除。`exts` 按扩展名排除。 `root_file_exts` 仅排除输入根目录下对应扩展名的文件。
- `include` 按名称强制保留，`include_paths` 按相对路径强制保留。强制保留优先于排除，强制保留整个目录时也保留其中的内容。
- 用 `"edition": "standard"` 可采用脚本的通用规则，`file_rules` 对应字段的列表会整体替换。只提供 `file_rules` 时，从空规则开始。要只选择指定路径，可将 `files` 设为 `["*"]` 再用 `include_paths` 列出路径。

下面是从基础配置复制并修改后的「项目 + 客户」组合配置示例。复制和打包阶段各有自己的文件规则。

```json
{
  "copy": {
    "edition": "standard",
    "file_rules": {
      "exts": [".pyc", ".pyo"],
      "file_paths": ["config/internal.yaml"],
      "include_paths": ["config/customer.yaml", "requirements.txt"]
    }
  },
  "package": {
    "format": "zip",
    "file_rules": {
      "file_paths": ["config/test.yaml"]
    }
  }
}
```

图纸预处理的实际运行入口是 `main.py`，参数为 `["{test_project}", "all"]`。混淆时按 `obfuscate.keep_paths` 保留两个根目录启动脚本及 OCR 资源路径。使用基础配置时，也按这套入口和参数运行，并保留运行需要的路径。复制和交付规则按确认的客户要求填写。
