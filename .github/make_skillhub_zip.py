#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打腾讯 SkillHub 专用包: git archive 当前 HEAD → LICENSE 改 .txt(平台拒绝无扩展名文件) → 版号命名 zip
用法: python .github/make_skillhub_zip.py   (在仓库根目录跑, 输出到 ~/Downloads)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ver = re.search(r'^version: "([^"]+)"', open(os.path.join(repo, "SKILL.md"), encoding="utf-8").read(),
                re.M).group(1)
out = os.path.join(os.path.expanduser("~"), "Downloads", f"chanlun-engine-skill-v{ver}-skillhub.zip")

with tempfile.TemporaryDirectory() as td:
    tar = os.path.join(td, "a.tar")
    subprocess.run(["git", "-C", repo, "archive", "-o", tar, "HEAD",
                    ":(exclude).github", ":(exclude).gitignore"], check=True)
    src = os.path.join(td, "x")
    os.makedirs(src)
    subprocess.run(["tar", "-xf", tar, "-C", src], check=True)
    for p in (os.path.join(src, "LICENSE"), os.path.join(src, "engine", "chanpy", "LICENSE")):
        if os.path.exists(p):
            shutil.move(p, p + ".txt")
    npath = os.path.join(src, "engine", "chanpy", "NOTICE.md")
    if os.path.exists(npath):
        n = open(npath, encoding="utf-8").read().replace("LICENSE 原文见本目录", "LICENSE.txt 原文见本目录")
        open(npath, "w", encoding="utf-8").write(n)
    zf = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
    for root, _, files in os.walk(src):
        for f in files:
            p = os.path.join(root, f)
            zf.write(p, os.path.relpath(p, src))
    zf.close()

names = zipfile.ZipFile(out).namelist()
noext = [x for x in names if "." not in x.split("/")[-1]]
assert "SKILL.md" in names and not noext, f"打包校验失败: noext={noext}"
print(f"OK {out} ({len(names)} files, {os.path.getsize(out)//1024} KB, v{ver})")
