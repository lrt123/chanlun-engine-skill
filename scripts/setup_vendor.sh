#!/usr/bin/env bash
# 安装缠论引擎 vendor (Linux/VPS 用; Windows 用 setup_vendor.ps1)
# chan.py 钉 commit 429d6ed (2026-06-25, MIT) — 上游已静默两月, 不追 master
set -e
cd "$(dirname "$0")/.."
mkdir -p vendor
if [ ! -d vendor/chanpy ]; then
  git clone https://github.com/Vespa314/chan.py vendor/chanpy
fi
cd vendor/chanpy
git fetch --all -q
git checkout -q 429d6ed3043e27c93a003ba2b10e70a05575e1f5
echo "chan.py vendored @ $(git log -1 --format=%h)"
python3 -c "import sys; assert sys.version_info >= (3, 11), 'chan.py 需要 Python>=3.11'"
echo "OK. 依赖: pip install duckdb==1.3.2 (marketdb 查询用; 核心计算零第三方依赖)"
