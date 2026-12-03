# offline-python-wheelhouse

一个 DSH 技能（skill）：**为离线/内网机器打包 Python 依赖的整套 wheel**。

它解决的核心问题：在一台能联网的 Windows 上执行 `pip download -r requirements.txt`，
拿到的 wheel 拷到 Linux 服务器上装不上——因为 pip 的 `--platform` 只影响 wheel
**文件名标签匹配**，而依赖里的**环境标记仍按打包机本机求值**，于是 `uvloop`
（`sys_platform != "win32"`）这类包会被静默跳过，不报错、只是缺。

本技能用「按目标机环境求值 marker」的方式解析依赖，因此不会漏包。

## 目录结构

```
offline-python-wheelhouse/
├─ SKILL.md                 # 技能正文（六步流程 / glibc 对照 / 验证清单 / 报错表）
├─ TARGET-SERVER.md         # 本次打包目标的服务器环境档案（UOS 20 / x86_64 / cp310）
└─ scripts/
   ├─ fetch_wheels.py       # 打包脚本：解析 + 下载 + 校验 + 生成 lock 与 SHA256SUMS
   └─ install_offline.sh    # 目标机一键安装模板
```

## 装到自己的 DSH

1. 解压，得到 `offline-python-wheelhouse/` 目录（里面直接是 `SKILL.md`）。
2. 放到**用户技能目录**：

   ```powershell
   # Windows
   Copy-Item -Recurse -Force .\offline-python-wheelhouse "$env:USERPROFILE\.dsh\skills\"
   ```

   ```bash
   # Linux / macOS
   mkdir -p ~/.dsh/skills && cp -r offline-python-wheelhouse ~/.dsh/skills/
   ```

3. 新开一个会话，技能列表里应出现 `offline-python-wheelhouse`。
   之后直接描述任务即可自动命中，例如：

   > 帮我把 requirements.txt 打成离线安装包，目标服务器是麒麟 V10，aarch64，Python 3.11

   也可以显式点名：“用 offline-python-wheelhouse 技能打包”。

卸载：删掉 `~/.dsh/skills/offline-python-wheelhouse/` 即可。

## 不装 DSH 也能直接用脚本

```bash
python scripts/fetch_wheels.py -r requirements.txt -o wheels \
  --python 3.10 --platform linux --machine x86_64 --glibc 28
```

产物：`wheels/`（全部 wheel + `SHA256SUMS.txt` + `requirements.lock.txt`）+ 上级目录的
`requirements.lock.txt`。然后打 zip 拷到离线机：

```bash
zip -r wheels.zip wheels/
```

目标机上：

```bash
mkdir -p wheels && unzip -o wheels.zip -d wheels
( cd wheels && tr -d '\r' < SHA256SUMS.txt | sha256sum -c - )
python -m pip install --no-index --find-links=wheels --upgrade pip setuptools wheel
python -m pip install --no-index --find-links=wheels -r requirements.txt
python -m pip check
```

或直接 `EXPECT_PY=3.10 bash scripts/install_offline.sh`。

### 脚本参数

| 参数 | 说明 |
|---|---|
| `-r, --requirements` | 依赖文件，默认 `requirements.txt` |
| `-o, --out` | 输出目录，默认 `wheels` |
| `--python` | 目标主次版本，如 `3.10` / `3.12` |
| `--python-full` | 完整版本（影响 `Requires-Python` 判定），默认 `<python>.0` |
| `--platform` | `linux`（默认）或 `windows` |
| `--machine` | `x86_64` / `aarch64` / `amd64`，默认按平台推断 |
| `--glibc` | 目标机 glibc 小版本，`2.28` 写 `28`（默认 28） |
| `--index` | 可重复；默认清华镜像 + pypi.org |
| `--no-tools` | 不额外下载 `pip/setuptools/wheel` |

### 运行要求

- Python 3.8+，**且必须已安装 pip**（脚本复用 `pip._vendor.packaging`，
  这样版本/标签判定与 pip 完全一致）。
- 能访问 PyPI 或镜像（默认清华 `pypi.tuna.tsinghua.edu.cn`）。

## 已验证

- 用本脚本对 `fastapi / uvicorn[standard] / pydantic / pydantic-settings / httpx` 的
  实测打包，与人工交付的包**逐文件 sha256 一致**（26 个 Linux wheel，0 差异）。
- 生成的 `SHA256SUMS.txt` 为 LF 换行，Linux `sha256sum -c` 可直接通过。
- 目标环境样本见 `TARGET-SERVER.md`（UOS Server 20 / x86_64 / Python 3.10.19 / glibc 2.28）。

## 版本

v1.0 · 2026-11-27
