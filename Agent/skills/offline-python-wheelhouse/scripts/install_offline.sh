#!/usr/bin/env bash
# =====================================================================
# 离线机上的一键安装脚本（和 wheels.zip 放在同一目录）
# 用法：
#   EXPECT_PY=3.10 bash install_offline.sh            # 默认 requirements.txt
#   EXPECT_PY=3.10 REQ=requirements.lock.txt bash install_offline.sh
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")"
export PIP_DISABLE_PIP_VERSION_CHECK=1

EXPECT_PY="${EXPECT_PY:-}"     # 例：3.10；不填则只打印不校验
REQ="${REQ:-requirements.txt}"

echo "==================== 0. 环境自检 ===================="
uname -m
command -v python >/dev/null 2>&1 || { echo "!! 找不到 python，先激活目标环境"; exit 1; }
python -V
python -m pip --version || { echo "!! 该 python 没有 pip"; exit 1; }
GLIBC_VER=$(getconf GNU_LIBC_VERSION 2>/dev/null || true)
[ -n "$GLIBC_VER" ] || GLIBC_VER=$(ldd --version 2>&1 | head -n 1 || true)
echo "glibc: ${GLIBC_VER:-unknown}"

PYVER=$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')
if [ -n "$EXPECT_PY" ] && [ "$PYVER" != "$EXPECT_PY" ]; then
  echo "!! 当前 Python 是 $PYVER，不是期望的 $EXPECT_PY，环境激活错误？"
  exit 1
fi

if [ ! -d wheels ]; then
  [ -f wheels.zip ] || { echo "!! 当前目录没有 wheels.zip"; exit 1; }
  echo "=== 解压 wheels.zip ==="
  mkdir -p wheels
  if command -v unzip >/dev/null 2>&1; then
    unzip -o -q wheels.zip -d wheels
  else
    python -m zipfile -e wheels.zip wheels
  fi
fi

# 校验完整性；清单可能是 CRLF，先去掉 \r
if [ -f wheels/SHA256SUMS.txt ] && command -v sha256sum >/dev/null 2>&1; then
  echo "=== 校验 wheel 完整性 ==="
  if ( cd wheels && tr -d '\r' < SHA256SUMS.txt | sha256sum -c --quiet - ); then
    echo "校验通过"
  else
    echo "!! 校验失败：'No such file' 多为清单 CRLF（用 tr -d '\\r'），'FAILED' 多为传输损坏"
    exit 1
  fi
fi

echo
echo "==================== 1. 离线升级 pip ===================="
python -m pip install --no-index --find-links=wheels --upgrade pip setuptools wheel

echo
echo "==================== 2. 离线安装依赖（$REQ） ===================="
python -m pip install --no-index --find-links=wheels -r "$REQ"

echo
echo "==================== 3. 校验 ===================="
python -m pip check || echo "!! pip check 报冲突，先看上面输出"
python -m pip list --format=freeze | sort | head -60

echo
echo "完成。"
