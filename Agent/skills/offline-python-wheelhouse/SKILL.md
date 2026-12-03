---
name: offline-python-wheelhouse
description: 给离线/内网机器打包 Python 依赖的整套 wheel：按【目标机】的平台与 Python 版本解析依赖（包括 uvloop 这类靠平台 marker 才能装上的包），只下 cpXY+manylinux/win 轮子，校验后打成 zip，再在离线机用 --no-index 安装。Use when 离线安装, 内网部署, 不能联网装依赖, pip download 跨平台失败, wheels.zip, 目标机 glibc, air-gapped, offline pip install.
---

# 离线 Python 依赖打包

目标：在一台能联网的机器上，为**另一台不能联网的机器**准备好整套 wheel，
让对方 `pip install --no-index --find-links=<dir> -r requirements.txt` 一次装成功。

先把语言对齐：用用户当前对话的语言回答，但脚本里的注释保持英文或跟仓库一致。

## 第一步：问清三件事（不问就动手必错）

1. **目标机的 OS 和 CPU 架构**：`uname -m`（`x86_64` / `aarch64`）、`cat /etc/os-release`、
   Windows 则是 `win_amd64`。国产化环境（统信 UOS、麒麟）用 `cat /etc/os-release` 看底座。
2. **目标机的 Python 版本**：`python -V`，要精确到 `3.10.19` 这种。注意 conda/venv 与系统
   python 常常是两个版本，必须确认应用实际用的那个。
3. **目标机 glibc**：`ldd --version | head -1` 或 `getconf GNU_LIBC_VERSION`。
   它决定能装多新的 manylinux 轮子（见下表）。

顺带确认：目标机有没有 pip（`python -m pip --version`）、是否 root、装进哪个环境。

## 第二步：判定需要哪种 wheel

| 目标 | wheel 标签 |
|---|---|
| Linux x86_64 | `cp3XY-cp3XY-manylinux*_x86_64` 或纯 Python 的 `py3-none-any` |
| Linux aarch64 | `...-manylinux*_aarch64` |
| Windows | `...-win_amd64` |

glibc 与 manylinux 标签的对应关系（标签后缀数字 = 要求的最低 glibc 小版本）：

| 标签 | 需要 glibc ≥ | 常见系统 |
|---|---|---|
| `manylinux1` | 2.5 | 很老的 CentOS |
| `manylinux2010` | 2.12 | CentOS 6 |
| `manylinux2014` / `manylinux_2_17` | 2.17 | CentOS 7、UOS 20、麒麟 V10 |
| `manylinux_2_28` | 2.28 | Debian 10 / UOS 20 高版本、RHEL 9 |
| `manylinux_2_34` | 2.34 | Ubuntu 22.04+ |

规则：**打包时按目标机能接受的最宽松标签去选**，宁可选 old（兼容性大），不要选 new。

## 第三步：判定用哪条路线

### 路线 A：有一台联网的 Linux 打包机（最省事，优先）

只要有任意一台联网 Linux，且 Python 版本与目标一致（或能装同一个版本）：

```bash
python3.10 -m venv /tmp/pack && . /tmp/pack/bin/activate
pip download -r requirements.txt -d wheels --only-binary=:all:
```

本机的 marker 环境与目标一致，没有下面所有坑。

### 路线 B：只有 Windows（跨平台打包）—— 有坑

`pip download` 的两个硬限制：

1. `--platform/--python-version/--abi/--implementation` 必须配 `--only-binary=:all:`
   （或 `--no-deps`），否则 pip 直接 `CommandError`。
2. **`--platform` 只影响 wheel 文件名标签匹配，环境标记仍按打包机本机求值**。
   源码：`pip/_internal/req/req_install.py` 的 `match_markers()` →
   `Marker.evaluate({"extra": ...})`，而 `packaging` 会把本机 `default_environment()`
   合并进去。后果（Windows 给 Linux 打包时）：

   | 依赖 | 标记 | 结果 |
   |---|---|---|
   | `uvloop` | `sys_platform != "win32"` | 被跳过 → 目标机 `No matching distribution found for uvloop` |
   | `exceptiongroup` | `python_version < "3.11"` | 被跳过 → 目标机 py3.10 运行时报 ImportError |
   | `colorama` | `sys_platform == "win32"` | 反而被下进来（无害，Linux 上不会装） |

   它**不会报错，只会静默漏包**，这是最难查的地方。

可以用 `--no-deps` + 手工扁平清单绕过（不解析依赖就不求值依赖 marker）：

```powershell
pip download --no-deps -d wheels -r lock.txt `
  --only-binary=:all: --platform manylinux2014_x86_64 --python-version 310 `
  --implementation cp --abi cp310
```

但前提是你已经有一份完整的扁平清单（含 `uvloop` 这类包），否则不如走路线 C。

### 路线 C：用本技能的脚本（推荐，能处理 marker）

`scripts/fetch_wheels.py`：不走 pip 的解析器，自己按**目标机环境**解析。

```bash
# Linux x86_64 / cp310 / glibc 2.28
python scripts/fetch_wheels.py -r requirements.txt -o wheels \
  --python 3.10 --platform linux --machine x86_64 --glibc 28

# Windows / cp312
python scripts/fetch_wheels.py -r requirements.txt -o wheels \
  --python 3.12 --platform windows
```

它做的事：

- 走 PEP 503 simple 索引（默认清华镜像，失败回落 pypi.org），带重试；
- 用 pip 自带的 `pip._vendor.packaging` 判标签、版本、`Requires-Python`；
- 依赖元数据直接读下载到的 wheel 里的 `*.dist-info/METADATA`；
- **环境标记用伪造的「目标机环境」求值**（`python_version`、`sys_platform`、
  `platform_machine`、`extra`），所以 `uvloop`、`exceptiongroup` 不会漏；
- 迭代到不动点，约束收紧时重选版本；`uvicorn[standard]` 这类 extras 会被展开；
- 直接落盘并按索引里的 sha256 校验，写 `SHA256SUMS.txt`（**LF 换行**）和 lock；
- 顺带下载 `pip/setuptools/wheel`，用于在离线机先升级 pip（老 pip 读不了新 metadata）；
  不需要就加 `--no-tools`。

## 第四步：打包后必须做的四项验证（别跳过）

1. **依赖图自检**：脚本最后会打印一致性问题并返回非 0，必须看到「通过」。
2. **无源码包**：`ls wheels/*.tar.gz` 必须为空。有 sdist 说明该版本没有对应 wheel，
   离线机上编译大概率失败 —— 换版本或换包。
3. **文件名标签正确**：`ls wheels/` 里每个应该是 `cpXY` 或 `py3-none-any`，
   不能出现别的 Python 版本、`win_amd64`（给 Linux 打包时）、更高 glibc 标签。
4. **用真 pip 做一次离线演练**（不装，只解析）：

   ```bash
   pip install --no-index --find-links=wheels -r requirements.txt --dry-run \
     --target /tmp/x --platform manylinux2014_x86_64 --python-version 310 \
     --implementation cp --abi cp310 --only-binary=:all:
   ```

   看到 `Would install ...` 且 exit 0 才算过。注意：在 Windows 上演练时，
   `uvloop`/`exceptiongroup` 仍会因本机 marker 被跳过，所以这一步只能验证
   「标签和版本相容」，最终完整性仍需第 1 项。

## 第五步：打成可传输的包

```powershell
Compress-Archive -Path .\wheels\* -DestinationPath .\wheels.zip -Force   # PowerShell
```

```bash
zip -r wheels.zip wheels/                                               # Linux
```

**关键**：`SHA256SUMS.txt` 必须是 **LF 换行**。用 PowerShell 的 `Set-Content` /
`Out-File` 写出来的是 CRLF，Linux 上 `sha256sum -c` 会把 `\r` 当成文件名的一部分，
27 个文件会全部报 `No such file or directory` 和 `N listed files could not be read`。
脚本已经用 `newline="\n"` 保证 LF；自己手写时用
`[System.IO.File]::WriteAllText($p, (($lines -join "`n") + "`n"), $enc)`。

## 第六步：目标机安装

把 `wheels.zip` 和 `scripts/install_offline.sh` 拷过去（scp / U 盘 / 堡垒机均可）。

```bash
cd /path/to/app
mkdir -p wheels && unzip -o wheels.zip -d wheels
( cd wheels && tr -d '\r' < SHA256SUMS.txt | sha256sum -c - )   # 校验完整性

python -m pip install --no-index --find-links=wheels --upgrade pip setuptools wheel
python -m pip install --no-index --find-links=wheels -r requirements.txt
python -m pip check
python -c "import <关键包>; print('ok')"
```

或者直接 `bash install_offline.sh`（模板见 `scripts/install_offline.sh`，
会自动做架构/Python 版本自检、校验、升级、安装、冒烟）。

`--no-index` = 完全不联网；`--find-links` = 只从本地目录找；两个必须一起用。

## 交付物布局

```
wheels.zip          # 全部 wheel + SHA256SUMS.txt + requirements.lock.txt
install_offline.sh  # 目标机一键安装
requirements.lock.txt  # 精确版本，可直接当 -r 用
```

## 常见报错

| 报错 | 原因 | 处理 |
|---|---|---|
| `No matching distribution found for uvloop` | 打包时被 marker 跳过 | 用路线 C，或手工补 `uvloop` |
| `is not a supported wheel on this platform` | 标签不匹配（错 Python 版本/架构/glibc 太老） | 核对 `uname -m`、`python -V`、`ldd --version` |
| `Could not find a version that satisfies ... (from versions: none)` | `--find-links` 路径不对或没解压 | `ls wheels/*.whl` |
| `metadata-generation-failed` / 读 wheel 报错 | 目标机 pip 太老（< 24） | 先 `--upgrade pip`（wheel 里带上 pip） |
| `ImportError: BaseExceptionGroup` | 缺 `exceptiongroup`（py<3.11） | 打包时补上 |
| `sha256sum: 'x.whl'\r: No such file...` | 校验清单是 CRLF | `tr -d '\r' < SHA256SUMS.txt \| sha256sum -c -` |
| 装到一半开始编译 | 混进了 sdist | 重新打包，确保 `--only-binary=:all:` |

## 硬性注意事项

- **必须确认装的是目标环境**：`which python` / `python -V`，conda 环境要 `conda activate`。
- **Windows PowerShell 5.1 的脚本用纯 ASCII 写**，否则中文注释会按 GBK 解析、语法报错；
  `.sh` 必须是 LF 换行，否则 `$'\r': command not found`。
- **`requirements.txt` 只钉了顶层包**时，17 个左右的传递依赖是浮动版本。交付到离线机后
  不好改，建议对关键组合做一次 API 级核对（例如 uvicorn 与 websockets/httptools/uvloop），
  或干脆用 `requirements.lock.txt` 固定下来。
- **extras 要显式保留**：`uvicorn` 和 `uvicorn[standard]` 装出来的东西差一大堆
  （uvloop/httptools/watchfiles/websockets），别在整理依赖时丢掉 `[standard]`。
- **Docker 场景**：依赖进镜像还需要基础镜像本身也离线（`docker save` / `docker load`），
  并在 Dockerfile 里用 `RUN pip install --no-index --find-links=/wheels -r requirements.txt`。
