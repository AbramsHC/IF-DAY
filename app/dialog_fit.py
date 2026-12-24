# -*- coding: utf-8 -*-
"""让对话框在矮屏/窄屏上自动收缩到可用屏幕范围。"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog


class DialogFitFilter(QObject):
    """在 QDialog 显示时把初始尺寸限制在当前屏幕可用区域内。"""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QDialog):
            try:
                screen = obj.screen() or QGuiApplication.primaryScreen()
                if screen is not None:
                    avail = screen.availableGeometry()
                    max_w = max(280, avail.width() - 32)
                    max_h = max(200, avail.height() - 32)
                    w = min(obj.width(), max_w)
                    h = min(obj.height(), max_h)
                    if w != obj.width() or h != obj.height():
                        obj.resize(w, h)
                    frame = obj.frameGeometry()
                    nx = min(max(frame.left(), avail.left()),
                             max(avail.left(), avail.right() - frame.width() + 1))
                    ny = min(max(frame.top(), avail.top()),
                             max(avail.top(), avail.bottom() - frame.height() + 1))
                    if nx != frame.left() or ny != frame.top():
                        obj.move(nx, ny)
            except Exception:
                pass
        return False


def install_dialog_fit_filter(app):
    """在 QApplication 上安装一次，返回过滤器对象。"""
    existing = getattr(app, "_dialog_fit_filter", None)
    if existing is not None:
        return existing
    filt = DialogFitFilter(app)
    app.installEventFilter(filt)
    app._dialog_fit_filter = filt
    return filt
