# -*- coding: utf-8 -*-
"""触屏列表滚动与双击展开。

QScroller 会占用列表/树上的触摸手势，Android 上会出现“单指能滚、双击不再
展开”的问题。这里：
- 所有滚动区都启用 QScroller；Android 用左键拖动手势，触摸由 Qt 合成；
- 双击事件仍由系统合成（MouseButtonDblClick），由本过滤器拦截并补发
  QTreeWidget/QListWidget 的展开和 itemDoubleClicked 动作，避免被 QScroller 吞掉。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QApplication,
                               QListWidget, QScroller, QTreeWidget)

from app.runtime_paths import IS_ANDROID


def _find_item_view(obj):
    if not isinstance(obj, QObject):
        return None
    widget = obj
    while widget is not None:
        if isinstance(widget, QAbstractItemView):
            return widget
        widget = widget.parent()
    return None


class TouchScrollFilter(QObject):
    """列表、树、滚动区、文本区单指滚动；Android 同时恢复双击展开。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_double = (0.0, None, None)

    def _view_at(self, event, obj):
        view = _find_item_view(obj)
        if view is not None:
            return view
        try:
            widget = QApplication.widgetAt(event.globalPosition().toPoint())
        except Exception:
            widget = None
        return _find_item_view(widget)

    def _trigger_double(self, view, global_pos):
        pos = view.viewport().mapFromGlobal(global_pos.toPoint())
        if isinstance(view, QTreeWidget):
            item = view.itemAt(pos)
            if item is None:
                return False
            view.setCurrentItem(item)
            if item.childCount() > 0:
                item.setExpanded(not item.isExpanded())
            try:
                view.itemDoubleClicked.emit(item, 0)
            except Exception:
                pass
            return True
        if isinstance(view, QListWidget):
            item = view.itemAt(pos)
            if item is None:
                return False
            view.setCurrentItem(item)
            try:
                view.itemDoubleClicked.emit(item)
            except Exception:
                pass
            return True
        index = view.indexAt(pos)
        if not index.isValid():
            return False
        view.setCurrentIndex(index)
        try:
            view.doubleClicked.emit(index)
        except Exception:
            pass
        return True

    def _handle_double_click(self, event, obj):
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        view = self._view_at(event, obj)
        if view is None:
            return False
        global_pos = event.globalPosition()
        now = time.monotonic()
        last_time, last_view, last_pos = self._last_double
        if (last_view is view and now - last_time < 0.25
                and (global_pos - last_pos).toPoint().manhattanLength() < 24):
            # QWindow/QWidget 可能各收到一份同一双击事件，只处理一次。
            self._last_double = (now, view, global_pos)
            return True
        if self._trigger_double(view, global_pos):
            self._last_double = (now, view, global_pos)
            return True
        return False

    def eventFilter(self, obj, event):
        if IS_ANDROID and event.type() == QEvent.Type.MouseButtonDblClick:
            try:
                if self._handle_double_click(event, obj):
                    return True
            except Exception:
                pass
        if (event.type() in (QEvent.Type.Polish, QEvent.Type.Show)
                and isinstance(obj, QAbstractScrollArea)):
            try:
                viewport = obj.viewport()
                if (viewport is not None
                        and not viewport.property("ifday_touch_scroller")):
                    # Android 使用左键拖动手势，触摸仍由 Qt 合成为鼠标拖动；
                    # 其他平台保持原生的触摸手势。
                    gesture = (
                        QScroller.ScrollerGestureType.LeftMouseButtonGesture
                        if IS_ANDROID else
                        QScroller.ScrollerGestureType.TouchGesture)
                    QScroller.grabGesture(viewport, gesture)
                    viewport.setProperty("ifday_touch_scroller", True)
            except Exception:
                pass
        return False


def install_touch_scroll_filter(app):
    """在 QApplication 上安装一次。"""
    existing = getattr(app, "_ifday_touch_scroll_filter", None)
    if existing is not None:
        return existing
    filt = TouchScrollFilter(app)
    app.installEventFilter(filt)
    app._ifday_touch_scroll_filter = filt
    return filt
