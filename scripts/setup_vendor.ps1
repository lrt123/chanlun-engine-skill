# 安装缠论引擎 vendor (Windows; Linux 用 setup_vendor.sh)
# chan.py 钉 commit 429d6ed (2026-06-25, MIT) — 上游已静默, 不追 master
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
New-Item -ItemType Directory -Force vendor | Out-Null
if (-not (Test-Path vendor/chanpy)) {
  git clone https://github.com/Vespa314/chan.py vendor/chanpy
}
Set-Location vendor/chanpy
git fetch --all -q
git checkout -q 429d6ed3043e27c93a003ba2b10e70a05575e1f5
Write-Host "chan.py vendored @ $(git log -1 --format=%h)"
python -c "import sys; assert sys.version_info >= (3, 11), 'chan.py needs Python>=3.11'"
Write-Host "OK. 可选依赖: pip install duckdb==1.3.2 (marketdb 查询用)"
