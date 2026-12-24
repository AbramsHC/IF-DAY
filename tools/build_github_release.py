#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总 Windows/Android 发布物并生成 GitHub Release 的 update.json。

用法：
    python tools/build_github_release.py
    python tools/build_github_release.py --android-apk dist\\IFDAY-X-android-arm64.apk
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.version import VERSION  # noqa: E402

DIST = ROOT / "dist"
OUT = DIST / "github-release"
REPO_URL = "https://github.com/AbramsHC/IF-DAY"


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def notes_for_version(version: str) -> list[str]:
    path = ROOT / "CHANGELOG.md"
    if not path.exists():
        return []
    inner = False
    notes: list[str] = []
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inner = f"v{version}" in line
            current = None
            continue
        if not inner:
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


def main() -> int:
    ap = argparse.ArgumentParser(description="整理 GitHub Release 资产")
    ap.add_argument("--android-apk", default="",
                    help="Android APK 路径；默认 dist/IFDAY-<version>-android-arm64.apk")
    args = ap.parse_args()
    release_dir = DIST / f"IFDAY-{VERSION}"
    win_exe = release_dir / "IFDAY.exe"
    win_zip = DIST / f"IFDAY-{VERSION}-win64.zip"
    android_apk = pathlib.Path(args.android_apk) if args.android_apk else (
        DIST / f"IFDAY-{VERSION}-android-arm64.apk")
    for path in (win_exe, win_zip, android_apk):
        if not path.exists():
            raise SystemExit(f"缺少发布文件：{path}")
    OUT.mkdir(parents=True, exist_ok=True)
    stable_exe = OUT / "IFDAY.exe"
    stable_apk = OUT / "IFDAY-android-arm64.apk"
    shutil.copy2(win_exe, stable_exe)
    shutil.copy2(android_apk, stable_apk)
    manifest = {
        "name": "IF DAY",
        "app_id": "IFDAY",
        "version": VERSION,
        "build_date": "",
        "release_url": f"{REPO_URL}/releases/tag/v{VERSION}",
        "download_base": f"{REPO_URL}/releases/download/v{VERSION}",
        "notes": notes_for_version(VERSION),
        "windows": {
            "asset": "IFDAY.exe",
            "sha256": sha256(stable_exe),
            "size": stable_exe.stat().st_size,
        },
        "android": {
            "asset": "IFDAY-android-arm64.apk",
            "sha256": sha256(stable_apk),
            "size": stable_apk.stat().st_size,
        },
    }
    try:
        from app.version import BUILD_DATE
        manifest["build_date"] = BUILD_DATE
    except Exception:
        pass
    (OUT / "update.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    notes = ["# IF DAY v" + VERSION + " — GitHub Release", ""]
    notes += [f"- {n}" for n in manifest["notes"]]
    notes += [
        "",
        f"Windows 自动更新文件：`IFDAY.exe`（SHA-256 `{manifest['windows']['sha256']}`）",
        f"Android 自动更新文件：`IFDAY-android-arm64.apk`（SHA-256 `{manifest['android']['sha256']}`）",
        f"Windows 完整包：`IFDAY-{VERSION}-win64.zip`",
    ]
    (OUT / "release-notes.md").write_text("\n".join(notes) + "\n",
                                          encoding="utf-8")
    print("GitHub release assets:")
    for path in (stable_exe, stable_apk, win_zip, OUT / "update.json",
                 OUT / "release-notes.md"):
        print(f"  {path}  ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
