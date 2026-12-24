# -*- coding: utf-8 -*-
"""主窗口的 GitHub 版本查询与自动更新流程。"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from app.runtime_paths import IS_ANDROID, IS_FROZEN, USER_ROOT
from app.update import (RELEASE_LATEST_URL, UPDATE_FEED_URL, UpdateChecker,
                        UpdateDownloader, asset_download_url, asset_spec,
                        is_dismissed, is_newer, mark_checked, mark_dismissed,
                        should_auto_check)
from app.version import APP_NAME, VERSION


class UpdateUIMixin:
    """使用 GitHub Release 最新版本清单执行查询、下载和安装。"""

    def _auto_check_updates(self):
        if not should_auto_check():
            return
        self._start_update_check(silent=True)

    def _manual_check_updates(self):
        self._start_update_check(silent=False)

    def _start_update_check(self, silent=False):
        if getattr(self, "_update_checker", None) is not None:
            return
        if getattr(self, "_update_downloader", None) is not None:
            return
        if not silent:
            self._log("正在检查更新…")
        checker = UpdateChecker(self)
        self._update_checker = checker
        checker.finished.connect(
            lambda manifest, s=silent: self._on_update_manifest(manifest, s))
        checker.failed.connect(
            lambda msg, s=silent: self._on_update_failed(msg, s))
        checker.start()

    def _on_update_manifest(self, manifest, silent=False):
        checker = getattr(self, "_update_checker", None)
        self._update_checker = None
        if checker is not None:
            try:
                checker.deleteLater()
            except Exception:
                pass
        remote = str(manifest.get("version") or "")
        mark_checked(remote)
        if not is_newer(remote, VERSION):
            if not silent:
                QMessageBox.information(
                    self, "检查更新",
                    f"当前已是最新版本 v{VERSION}。")
            return
        if silent and is_dismissed(remote):
            return
        self._show_update_prompt(manifest)

    def _on_update_failed(self, message, silent=False):
        checker = getattr(self, "_update_checker", None)
        self._update_checker = None
        if checker is not None:
            try:
                checker.deleteLater()
            except Exception:
                pass
        if silent:
            return
        QMessageBox.warning(self, "检查更新失败", message)

    def _show_update_prompt(self, manifest):
        remote = str(manifest.get("version") or "")
        notes = manifest.get("notes") or []
        if not isinstance(notes, list):
            notes = [str(notes)]
        box = QMessageBox(self)
        box.setWindowTitle("发现新版本")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"发现新版本 v{remote}（当前 v{VERSION}）")
        brief = "\n".join(f"• {str(n)}" for n in notes[:6])
        box.setInformativeText(
            (brief + ("\n…" if len(notes) > 6 else "")) if brief
            else "是否下载并安装更新？")
        action_text = "下载并安装" if IS_ANDROID else "立即更新"
        install_btn = box.addButton(action_text, QMessageBox.ButtonRole.AcceptRole)
        later_btn = box.addButton("稍后", QMessageBox.ButtonRole.RejectRole)
        release_btn = box.addButton("打开发布页", QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(install_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is install_btn:
            self._begin_update_download(manifest)
        elif clicked is release_btn:
            self._open_update_page(manifest)
        elif clicked is later_btn:
            mark_dismissed(remote)

    def _open_update_page(self, manifest=None):
        url = ""
        if isinstance(manifest, dict):
            url = str(manifest.get("release_url") or "")
        if not url:
            url = RELEASE_LATEST_URL
        QDesktopServices.openUrl(QUrl(url))

    def _begin_update_download(self, manifest):
        if getattr(self, "_update_downloader", None) is not None:
            return
        platform = "android" if IS_ANDROID else "windows"
        spec = asset_spec(manifest, platform)
        asset = str(spec.get("asset") or "")
        sha256 = str(spec.get("sha256") or "").lower()
        try:
            expected_size = int(spec.get("size") or 0)
        except (TypeError, ValueError):
            expected_size = 0
        if not asset or not sha256:
            QMessageBox.warning(
                self, "检查更新", "发布清单缺少当前平台的更新文件或校验值。")
            return
        if not IS_ANDROID and not IS_FROZEN:
            QMessageBox.information(
                self, "源码模式",
                "自动替换只适用于 Windows 打包版。\n"
                "当前是源码模式，将打开发布页供你下载新版本。")
            self._open_update_page(manifest)
            return
        version = str(manifest.get("version") or "")
        if IS_ANDROID:
            # 文件名带上目标版本，避免 OPPO 等系统安装器按内容 URI 缓存旧 APK。
            safe_version = version.replace("/", "_").replace("\\", "_")
            dest = USER_ROOT / "updates" / f"{safe_version}-{asset}"
        else:
            dest = pathlib.Path(tempfile.gettempdir()) / "IFDAY-update" / asset
        url = asset_download_url(manifest, asset)
        self._update_manifest = manifest
        self._update_dest = dest
        dialog = QProgressDialog(
            f"正在下载 IF DAY v{version}…", "取消", 0, expected_size or 0, self)
        dialog.setWindowTitle("正在更新")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(self._cancel_update_download)
        self._update_progress = dialog
        downloader = UpdateDownloader(self)
        self._update_downloader = downloader
        self._update_cancelled = False
        downloader.progress.connect(self._on_update_download_progress)
        downloader.finished.connect(self._on_update_download_finished)
        downloader.failed.connect(self._on_update_download_failed)
        dialog.show()
        downloader.start(url, dest, sha256, expected_size)

    def _cancel_update_download(self):
        self._update_cancelled = True
        downloader = getattr(self, "_update_downloader", None)
        if downloader is not None:
            downloader.cancel()

    def _on_update_download_progress(self, received, total):
        dialog = getattr(self, "_update_progress", None)
        if dialog is None:
            return
        if total > 0:
            dialog.setMaximum(total)
            dialog.setValue(min(received, total))
        else:
            dialog.setMaximum(0)

    def _finish_update_dialog(self):
        dialog = getattr(self, "_update_progress", None)
        self._update_progress = None
        if dialog is not None:
            try:
                dialog.canceled.disconnect(self._cancel_update_download)
            except Exception:
                pass
            try:
                dialog.reset()
                dialog.close()
                dialog.deleteLater()
            except Exception:
                pass

    def _on_update_download_failed(self, message):
        self._finish_update_dialog()
        downloader = getattr(self, "_update_downloader", None)
        self._update_downloader = None
        if downloader is not None:
            try:
                downloader.deleteLater()
            except Exception:
                pass
        if getattr(self, "_update_cancelled", False):
            self._log("更新已取消")
            return
        QMessageBox.warning(self, "更新失败", message)

    def _on_update_download_finished(self, path):
        self._finish_update_dialog()
        downloader = getattr(self, "_update_downloader", None)
        self._update_downloader = None
        if downloader is not None:
            try:
                downloader.deleteLater()
            except Exception:
                pass
        manifest = getattr(self, "_update_manifest", None) or {}
        self._update_manifest = None
        if IS_ANDROID:
            self._launch_android_installer(path, manifest)
        else:
            self._install_windows_update(path, manifest)

    def _launch_android_installer(self, path, manifest):
        self._log(f"更新 APK 已下载：{path}")
        # Qt/p4a 的启动器通常只在首次启动时把 private.tar 解包到 files/app；
        # 仅安装新 APK 会继续运行旧代码。清掉版本标记，让新 APK 首次启动时重新解包。
        try:
            for marker in ("private.version", "libpybundle.version"):
                marker_path = USER_ROOT / marker
                if marker_path.exists():
                    marker_path.unlink()
            self._log("已清除旧版解包标记；安装完成后首次启动将加载新版本代码。")
        except OSError as exc:
            self._log(f"清理解包标记失败：{exc}")
        QMessageBox.information(
            self,
            "更新已下载",
            "更新 APK 已下载并通过 SHA-256 校验。\n\n"
            "点击“确定”后打开系统安装流程；如出现“打开方式”，"
            "请选择“软件包安装程序”。",
        )
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            return
        box = QMessageBox(self)
        box.setWindowTitle("更新下载完成")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText("更新已下载，但无法自动打开安装器。")
        box.setInformativeText(f"文件位置：\n{path}")
        open_btn = box.addButton("打开发布页", QMessageBox.ButtonRole.ActionRole)
        box.addButton("关闭", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            self._open_update_page(manifest)

    def _install_windows_update(self, path, manifest):
        target = pathlib.Path(sys.executable).resolve()
        if not IS_FROZEN or target.name.lower() != "ifday.exe":
            self._open_update_page(manifest)
            return
        new_path = pathlib.Path(path).resolve()
        temp_dir = pathlib.Path(tempfile.gettempdir()) / "IFDAY-update"
        temp_dir.mkdir(parents=True, exist_ok=True)
        helper = temp_dir / "install_update.ps1"
        error_log = temp_dir / "update_error.txt"

        def _q(value):
            return str(value).replace("'", "''")

        script = (
            "$ErrorActionPreference = 'Stop'\n"
            f"$target = '{_q(target)}'\n"
            f"$new = '{_q(new_path)}'\n"
            f"$waitPid = {os.getpid()}\n"
            "try {\n"
            "  while (Get-Process -Id $waitPid -ErrorAction SilentlyContinue) {\n"
            "    Start-Sleep -Milliseconds 250\n"
            "  }\n"
            "  Start-Sleep -Milliseconds 350\n"
            "  Copy-Item -LiteralPath $new -Destination $target -Force\n"
            "  Start-Process -FilePath $target -WorkingDirectory (Split-Path $target)\n"
            "} catch {\n"
            f"  Set-Content -LiteralPath '{_q(error_log)}' -Value $_.Exception.Message "
            "-Encoding UTF8\n"
            "  try { Start-Process -FilePath $target -WorkingDirectory (Split-Path $target) } catch {}\n"
            "}\n"
        )
        helper.write_text(script, encoding="utf-8-sig")
        QMessageBox.information(
            self, "更新已下载",
            "新版本已下载并通过校验。点击“确定”后程序将退出并自动完成替换重启。")
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-WindowStyle", "Hidden", "-File", str(helper)],
                creationflags=flags)
        except Exception as exc:
            QMessageBox.warning(self, "更新失败", f"无法启动更新程序：{exc}")
            return
        self._log("程序即将退出并安装更新。")
        QTimer.singleShot(350, QApplication.instance().quit)
