#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建带版本号的 Windows 单文件发布包。

用法：
    python tools/build_release.py
    python tools/build_release.py --no-zip

每次发布前更新 VERSION、app/version.py 与 CHANGELOG.md。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.version import (APP_ID, APP_NAME, APP_SUBTITLE, ASSISTANT, AUTHOR,
                         BILIBILI, BUILD_DATE, VERSION)  # noqa: E402

BUILD = ROOT / "build"
DIST = ROOT / "dist"


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def version_tuple(version: str) -> tuple[int, int, int, int]:
    nums = [int(x) for x in re.findall(r"\d+", version)[:4]]
    nums += [0] * (4 - len(nums))
    return tuple(nums[:4])  # type: ignore[return-value]


def check_versions() -> None:
    disk = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if disk != VERSION:
        raise SystemExit(
            f"版本不一致：VERSION={disk!r}，app/version.py={VERSION!r}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        raise SystemExit(f"VERSION 不是 主.次.修订 格式：{VERSION!r}")


def notes_for_version(version: str) -> list[str]:
    path = ROOT / "CHANGELOG.md"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    inside = False
    notes: list[str] = []
    current = None
    for line in lines:
        if line.startswith("## "):
            inside = f"v{version}" in line
            current = None
            continue
        if not inside:
            continue
        stripped = line.strip()
        if stripped.startswith("- "):
            notes.append(stripped[2:])
            current = len(notes) - 1
        elif current is not None and line[:1].isspace() and stripped:
            notes[current] = notes[current].rstrip() + " " + stripped
        else:
            current = None
    return notes[:30]


def make_version_info(version: str) -> pathlib.Path:
    path = BUILD / "version_info.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    nums = version_tuple(version)
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={nums},
    prodvers={nums},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', '{AUTHOR}'),
        StringStruct('FileDescription', 'IF DAY - If One Day'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', '{APP_ID}'),
        StringStruct('OriginalFilename', '{APP_ID}.exe'),
        StringStruct('LegalCopyright', '{AUTHOR}'),
        StringStruct('ProductName', '{APP_NAME}'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [0x0409, 1200])])
  ]
)
"""
    path.write_text(text, encoding="utf-8")
    return path


def run_pyinstaller(version_file: pathlib.Path) -> pathlib.Path:
    build_dist = BUILD / "release-dist"
    work = BUILD / "pyinstaller"
    specdir = BUILD / "spec"
    if build_dist.exists():
        shutil.rmtree(build_dist)
    build_dist.mkdir(parents=True, exist_ok=True)
    specdir.mkdir(parents=True, exist_ok=True)
    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--log-level", "WARN",
        "--name", APP_ID,
        "--icon", str(ROOT / "assets" / "IFDAY.ico"),
        "--version-file", str(version_file),
        "--paths", str(ROOT),
        "--exclude-module", "tkinter",
        "--add-data", f"{ROOT / 'data'}{sep}data",
        "--add-data", f"{ROOT / 'assets'}{sep}assets",
        "--add-data", f"{ROOT / 'VERSION'}{sep}.",
        "--distpath", str(build_dist),
        "--workpath", str(work),
        "--specpath", str(specdir),
        str(ROOT / "app" / "main.py"),
    ]
    print("PyInstaller:", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit(f"PyInstaller 构建失败（exit {proc.returncode}）")
    exe = build_dist / f"{APP_ID}.exe"
    if not exe.exists():
        raise SystemExit(f"未找到构建产物：{exe}")
    return exe


def make_release(exe: pathlib.Path, *, zip_it: bool) -> pathlib.Path:
    release_dir = DIST / f"{APP_ID}-{VERSION}"
    if release_dir.exists():
        shutil.rmtree(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    target_exe = release_dir / f"{APP_ID}.exe"
    shutil.copy2(exe, target_exe)
    for src, name in (
        (ROOT / "RELEASE_README.txt", "README.txt"),
        (ROOT / "CHANGELOG.md", "CHANGELOG.md"),
        (ROOT / "VERSION", "VERSION"),
        (ROOT / "CREDITS.txt", "CREDITS.txt"),
    ):
        if src.exists():
            shutil.copy2(src, release_dir / name)
    if (ROOT / "docs" / "发布与更新.md").exists():
        shutil.copy2(ROOT / "docs" / "发布与更新.md",
                     release_dir / "UPDATE_GUIDE.md")
    if (ROOT / "docs" / "联机对战.md").exists():
        shutil.copy2(ROOT / "docs" / "联机对战.md",
                     release_dir / "联机对战.md")
    if (ROOT / "server").exists():
        shutil.copytree(
            ROOT / "server", release_dir / "server",
            ignore=shutil.ignore_patterns("*.db", "*.db-*", "__pycache__", "*.pyc"),
        )
    credits = {
        "author": AUTHOR,
        "ai_assistant": ASSISTANT,
        "bilibili": BILIBILI,
    }
    manifest = {
        "name": APP_NAME,
        "app_id": APP_ID,
        "subtitle": APP_SUBTITLE,
        "version": VERSION,
        "build_date": BUILD_DATE,
        "file": f"{APP_ID}.exe",
        "sha256": sha256(target_exe),
        "size": target_exe.stat().st_size,
        "min_windows": "Windows 10/11 x64",
        "credits": credits,
        "notes": notes_for_version(VERSION),
    }
    (release_dir / "update.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8")
    if not zip_it:
        return release_dir
    zip_path = DIST / f"{APP_ID}-{VERSION}-win64.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(release_dir.rglob("*")):
            if p.is_file():
                zf.write(p, pathlib.Path(release_dir.name) / p.relative_to(release_dir))
    latest = {
        "name": APP_NAME,
        "app_id": APP_ID,
        "subtitle": APP_SUBTITLE,
        "version": VERSION,
        "build_date": BUILD_DATE,
        "file": zip_path.name,
        "sha256": sha256(zip_path),
        "size": zip_path.stat().st_size,
        "manifest": f"{release_dir.name}/update.json",
        "credits": credits,
        "download_url": "",
    }
    (DIST / "latest.json").write_text(
        json.dumps(latest, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser(description="构建 IF DAY 发布包")
    ap.add_argument("--no-zip", action="store_true", help="只输出发布目录，不压缩")
    args = ap.parse_args()
    check_versions()
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("缺少 PyInstaller：python -m pip install pyinstaller")
    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    version_file = make_version_info(VERSION)
    exe = run_pyinstaller(version_file)
    out = make_release(exe, zip_it=not args.no_zip)
    print(f"OK {APP_NAME} v{VERSION}")
    print(f"EXE : {exe}")
    print(f"OUT : {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
