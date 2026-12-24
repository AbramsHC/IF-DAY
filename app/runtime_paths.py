# -*- coding: utf-8 -*-
"""运行时路径：区分只读资源与可写的用户数据。

源码运行时沿用项目目录；PyInstaller 打包后：
- data/assets 从 exe 内置资源读取；
- 存档/瓦片缓存写到 %LOCALAPPDATA%\\IFDAY（IF_DAY_USER_DIR 可覆盖）；
- 在 exe 同目录放一个 portable.txt 可改用便携模式（数据写在 exe 旁）。

从 CMO-Lite v1.0.0 升级到 IF DAY 时，首次运行会把旧
%LOCALAPPDATA%\\CMO-Lite 用户数据复制到新目录。
Android 上资源与可写目录都位于 python-for-android 的 app 私有目录。
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys

from app.version import APP_ID

IS_FROZEN = bool(getattr(sys, "frozen", False))
IS_ANDROID = sys.platform.startswith("android")
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _resource_root() -> pathlib.Path:
    if IS_ANDROID:
        return _PROJECT_ROOT
    if IS_FROZEN:
        return pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(sys.executable).parent))
    return _PROJECT_ROOT


def _exe_root() -> pathlib.Path:
    if IS_FROZEN:
        return pathlib.Path(sys.executable).resolve().parent
    return _PROJECT_ROOT


def _local_base() -> pathlib.Path:
    local = os.environ.get("LOCALAPPDATA")
    return pathlib.Path(local) if local else pathlib.Path.home() / "AppData" / "Local"


def _user_root() -> pathlib.Path:
    if IS_ANDROID:
        return _PROJECT_ROOT
    if not IS_FROZEN:
        return _PROJECT_ROOT
    override = (os.environ.get("IF_DAY_USER_DIR")
                or os.environ.get("CMO_LITE_USER_DIR"))
    if override:
        return pathlib.Path(override)
    if (_exe_root() / "portable.txt").exists():
        return _exe_root()
    base = _local_base()
    target = base / APP_ID
    legacy = base / "CMO-Lite"
    if not target.exists() and legacy.exists():
        try:
            shutil.copytree(legacy, target)
        except OSError:
            # 复制失败时仍使用新目录；旧目录保留，避免阻断启动。
            pass
    return target


RESOURCE_ROOT = _resource_root()
USER_ROOT = _user_root()
DATA = RESOURCE_ROOT / "data"
ASSETS = RESOURCE_ROOT / "assets"
SAVE_DIR = USER_ROOT / "saves"
AUTO_SAVE_PATH = SAVE_DIR / "autosave.json"
CACHE_DIR = USER_ROOT / "cache"
