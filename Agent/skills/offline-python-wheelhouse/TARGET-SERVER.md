# 目标服务器环境档案（打包对象）

采集时间：2026-11-19　采集方式：现场终端截图 + 已执行命令的输出
用途：复核 wheel 标签选择（Python 标签、平台标签、glibc 下限）

## 系统与硬件

| 项 | 值 | 来源 |
|---|---|---|
| 主机名 | `iZvy202ah7ibfckgjyxtzpz` | `uname -a` |
| 操作系统 | UnionTech OS Server 20（`ID=uos`，`PLATFORM_ID=platform:uelc20`，`VERSION_CODENAME=kongzi`） | `/etc/os-release` |
| 内核 | `4.19.0-91.82.112.uelc20.x86_64 #1 SMP Thu Jul 21 14:59:52 CST 2022` | `uname -a` |
| 架构 | `x86_64`（海光 Hygon C86，AMD64 兼容） | `uname -a` |
| glibc | **2.28（推断）**——Debian 10 底座；现场未执行 `ldd --version`，建议复核 | 推断 |
| 时区 | CST（UTC+0800） | 内核构建时间 |

> glibc 复核命令：`ldd --version | head -1` 或 `getconf GNU_LIBC_VERSION`。
> 若结果 ≥ 2.28，本包选用的 `manylinux2014` / `manylinux_2_28` 标签均可装。

## Python

| 项 | 值 |
|---|---|
| 版本 | `Python 3.10.19 (main, Oct 21 2025, 16:43:05) [GCC 11.2.0] on linux` |
| 解释器来源 | 源码编译（GCC 11.2.0），非发行版自带 |
| 使用中的环境 | conda 环境 `jianshu_api` |
| 工作目录 | `/data/jianshu.API` |
| 登录用户 | `root` |
| 系统自带 python | 3.7（Debian 10 底座），**不可用于本包**，cp310 的 wheel 装不上去 |

## 运行中的服务

| 项 | 值 |
|---|---|
| 容器 | `jianshu-api`（同一镜像起了两个实例，`CONTAINER ID` 不同） |
| 镜像 | `jianshu-api:1.0.0` |
| 启动命令 | `uvicorn app.main:app` |
| 端口映射 | 宿主机 `0.0.0.0:15000` → 容器 `8000/tcp` |
| 日志路径 | `/data/logs/jianshu-api.log` |

## 由此确定的 wheel 标签

| 决策 | 结论 |
|---|---|
| Python ABI 标签 | `cp310` |
| 平台标签 | `manylinux2014_x86_64`（glibc 2.17 基线，向下兼容最好的选择） |
| 可接受上限 | `manylinux_2_28_x86_64`（本机 glibc 2.28） |
| 必须排除 | `manylinux_2_34+`、`win_amd64`、`macosx`、`cp37/cp38/cp311+` |
| 纯 Python 包 | `py3-none-any`，无平台风险 |

## 本轮交付的依赖组合

`requirements.txt`（5 个顶层 pin）：

```
fastapi==0.115.6
uvicorn[standard]==0.34.0
pydantic==2.10.4
pydantic-settings==2.7.0
httpx==0.28.1
```

解析后 22 个运行期依赖（= `requirements.lock.txt`）：

| 包 | 版本 | 包 | 版本 |
|---|---|---|---|
| fastapi | 0.115.6 | starlette | 0.41.3 |
| uvicorn | 0.34.0 | httpx | 0.28.1 |
| pydantic | 2.10.4 | httpcore | 1.0.9 |
| pydantic-core | 2.27.2 | h11 | 0.16.0 |
| pydantic-settings | 2.7.0 | anyio | 4.16.0 |
| annotated-types | 0.8.0 | certifi | 2026.10.23 |
| typing-extensions | 4.16.0 | idna | 3.20 |
| click | 8.5.1 | exceptiongroup | 1.3.1 |
| python-dotenv | 1.2.4 | httptools | 0.9.0 |
| pyyaml | 6.0.3 | uvloop | 0.23.0 |
| watchfiles | 1.3.0 | websockets | 16.1.1 |

外加工具链 `pip 26.3 / setuptools 84.2.1 / wheel 0.48.0 / packaging 26.3`
（用于在离线机先升级 pip），以及 Windows 专用 `colorama 0.4.6`（Linux 上不会安装）。

- wheel 总数：27（26 个在 Linux 生效 + 1 个 `colorama`）
- 体积：11.4 MB
- 全部为二进制 wheel，无 `.tar.gz`

## 环境标记（marker）为什么必须按此表求值

| 依赖 | 标记 | 目标机（linux/cp310）判定 |
|---|---|---|
| `uvloop` | `sys_platform != "win32"` | **需要**（在 Windows 上打包会被静默跳过） |
| `exceptiongroup` | `python_version < "3.11"` | **需要**（在 3.11+ 打包机上会被静默跳过） |
| `colorama` | `sys_platform == "win32"` | 不需要 |

这就是"在 Windows 上 `pip download` 出来、拷到 Linux 上装不上"的根本原因。
