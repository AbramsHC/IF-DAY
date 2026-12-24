# -*- coding: utf-8 -*-
"""CMO 风格深色主题：颜色常量和 QSS。"""

BG = "#12151a"
PANEL = "#181c22"
PANEL_ALT = "#1e232b"
BORDER = "#2a313b"
TEXT = "#c7d0da"
MUTED = "#7d8894"
ACCENT = "#5b9dd9"

QSS = f"""
* {{ outline: none; }}
QMainWindow, QWidget {{ background-color: {BG}; color: {TEXT};
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 12px; }}
QMenuBar {{ background-color: {PANEL}; border-bottom: 1px solid {BORDER}; }}
QMenuBar::item {{ padding: 4px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {BORDER}; }}
QMenu {{ background-color: {PANEL}; border: 1px solid {BORDER}; padding: 4px 0; }}
QMenu::item {{ padding: 4px 24px 4px 12px; }}
QMenu::item:selected {{ background: #26384a; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QToolBar {{ background-color: {PANEL}; border: none;
    border-bottom: 1px solid {BORDER}; spacing: 3px; padding: 2px; }}
QToolBar::separator {{ width: 1px; background: {BORDER}; margin: 3px 6px; }}
QDockWidget {{ color: {TEXT}; }}
QDockWidget::title {{ background-color: {PANEL_ALT}; padding: 4px 8px;
    border-bottom: 1px solid {BORDER}; text-align: left; }}
QTextEdit, QPlainTextEdit {{ background-color: #0e1116; color: {TEXT};
    border: 1px solid {BORDER}; }}
QListWidget {{ background-color: #0e1116; border: 1px solid {BORDER}; }}
QListWidget::item {{ padding: 2px 4px; }}
QListWidget::item:selected {{ background: #26384a; }}
QTreeWidget {{ background-color: #0e1116; color: {TEXT};
    border: 1px solid {BORDER}; }}
QTreeWidget::item {{ padding: 2px 2px; }}
QTreeWidget::item:selected {{ background: #26384a; }}
QTreeWidget::branch {{ background: transparent; }}
QHeaderView::section {{ background-color: {PANEL}; color: {MUTED};
    border: none; border-bottom: 1px solid {BORDER}; padding: 3px 6px; }}
QPushButton {{ background-color: {PANEL_ALT}; border: 1px solid {BORDER};
    padding: 3px 10px; color: {TEXT}; }}
QPushButton:hover {{ background: #263040; }}
QPushButton:checked {{ background: #2c4a63; border-color: {ACCENT}; }}
QComboBox {{ background-color: {PANEL_ALT}; border: 1px solid {BORDER};
    padding: 2px 6px; color: {TEXT}; }}
QStatusBar {{ background-color: {PANEL}; color: {MUTED}; }}
QScrollArea {{ border: none; }}
QLabel {{ background: transparent; }}
"""
