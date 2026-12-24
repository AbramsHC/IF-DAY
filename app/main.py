#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""启动 IF DAY 界面:python app/main.py"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from app.theme import QSS  # noqa: E402
from app.dialog_fit import install_dialog_fit_filter  # noqa: E402
from app.touch_ui import install_touch_scroll_filter  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.runtime_paths import ASSETS, IS_ANDROID  # noqa: E402
from app.version import APP_NAME, VERSION  # noqa: E402


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    install_dialog_fit_filter(app)
    install_touch_scroll_filter(app)
    icon_path = ASSETS / "IFDAY.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setStyleSheet(QSS)
    win = MainWindow()
    # 调试参数：--source esri|eox|relief|ocean  --overlays roads,labels
    args = sys.argv[1:]
    if "--source" in args:
        idx = args.index("--source")
        if idx + 1 < len(args):
            win.map_view.set_source(args[idx + 1])
    if "--overlays" in args:
        idx = args.index("--overlays")
        if idx + 1 < len(args):
            win.map_view.set_overlays(args[idx + 1].split(","))
    # Android 手机存在挖孔/系统手势安全区，普通窗口会在左侧留下白色安全区；
    # 游戏直接全屏显示，铺满整个屏幕。
    if IS_ANDROID:
        win.showFullScreen()
    else:
        win.show()
    # 启动后静默查询一次 GitHub Release；6 小时内不重复自动查询。
    QTimer.singleShot(4000, win._auto_check_updates)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
