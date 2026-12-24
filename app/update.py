# -*- coding: utf-8 -*-
"""GitHub Release 版本查询与更新下载。"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import time

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.runtime_paths import CACHE_DIR, IS_ANDROID
from app.version import VERSION

GITHUB_REPO = "AbramsHC/IF-DAY"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}"
UPDATE_FEED_URL = f"{GITHUB_URL}/releases/latest/download/update.json"
RELEASE_LATEST_URL = f"{GITHUB_URL}/releases/latest"
UPDATE_STATE_PATH = CACHE_DIR / "update_state.json"
USER_AGENT = f"IFDAY/{VERSION}"


def version_tuple(version: str) -> tuple[int, int, int]:
    nums = [int(x) for x in re.findall(r"\d+", str(version))[:3]]
    nums += [0] * (3 - len(nums))
    return tuple(nums[:3])  # type: ignore[return-value]


def is_newer(remote: str, local: str = VERSION) -> bool:
    return version_tuple(remote) > version_tuple(local)


def platform_key() -> str:
    return "android" if IS_ANDROID else "windows"


def asset_spec(manifest: dict, platform: str | None = None) -> dict:
    key = platform or platform_key()
    spec = manifest.get(key) if isinstance(manifest, dict) else None
    return spec if isinstance(spec, dict) else {}


def asset_download_url(manifest: dict, asset: str) -> str:
    base = str(manifest.get("download_base") or "").rstrip("/")
    if not base:
        base = f"{GITHUB_URL}/releases/download/v{manifest.get('version', '')}"
    return f"{base}/{asset}"


def load_update_state() -> dict:
    try:
        data = json.loads(UPDATE_STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_update_state(state: dict) -> None:
    try:
        UPDATE_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        UPDATE_STATE_PATH.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _request(url: str, timeout_ms: int) -> QNetworkRequest:
    req = QNetworkRequest(QUrl(url))
    req.setRawHeader(b"User-Agent", USER_AGENT.encode("utf-8"))
    req.setRawHeader(b"Accept", b"application/json, */*")
    req.setTransferTimeout(timeout_ms)
    try:
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
    except Exception:
        pass
    return req


class UpdateChecker(QObject):
    """下载 update.json 并返回版本清单。"""

    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None, feed_url: str | None = None):
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)
        self._reply = None
        self._feed_url = (os.environ.get("IF_DAY_UPDATE_FEED_URL")
                          or feed_url or UPDATE_FEED_URL)

    def start(self) -> None:
        if self._reply is not None:
            return
        reply = self._nam.get(_request(self._feed_url, 20000))
        self._reply = reply
        reply.finished.connect(lambda r=reply: self._on_finished(r))

    def _on_finished(self, reply) -> None:
        self._reply = None
        try:
            err = reply.error()
            status = reply.attribute(
                QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if err != QNetworkReply.NetworkError.NoError or (
                    status is not None and int(status) >= 400):
                self.failed.emit(
                    f"版本查询失败（HTTP {status or '网络错误'}）：{reply.errorString()}")
                reply.deleteLater()
                return
            raw = bytes(reply.readAll())
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("更新清单格式不正确")
            version = str(data.get("version") or "").strip()
            if not re.fullmatch(r"\d+\.\d+\.\d+", version):
                raise ValueError("更新清单缺少有效版本号")
            self.finished.emit(data)
        except Exception as exc:
            self.failed.emit(f"版本查询失败：{exc}")
        finally:
            try:
                reply.deleteLater()
            except Exception:
                pass


class UpdateDownloader(QObject):
    """下载更新文件、校验 SHA-256，并原子写入目标路径。"""

    progress = Signal(int, int)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)
        self._reply = None
        self._file = None
        self._part = None
        self._dest = None
        self._expected_sha = ""
        self._cancelled = False

    def start(self, url: str, dest: pathlib.Path, sha256: str,
              expected_size: int = 0) -> None:
        if self._reply is not None:
            return
        self._dest = pathlib.Path(dest)
        self._dest.parent.mkdir(parents=True, exist_ok=True)
        self._part = self._dest.with_name(self._dest.name + ".part")
        self._expected_sha = str(sha256 or "").lower()
        self._cancelled = False
        try:
            if self._part.exists():
                self._part.unlink()
            self._file = self._part.open("wb")
        except OSError as exc:
            self.failed.emit(f"无法写入更新文件：{exc}")
            return
        reply = self._nam.get(_request(url, 900000))
        self._reply = reply
        reply.downloadProgress.connect(self._on_progress)
        reply.readyRead.connect(lambda r=reply: self._on_ready(r))
        reply.finished.connect(lambda r=reply: self._on_finished(r))

    def cancel(self) -> None:
        self._cancelled = True
        if self._reply is not None:
            try:
                self._reply.abort()
            except Exception:
                pass

    def _on_progress(self, received: int, total: int) -> None:
        self.progress.emit(int(received), int(total))

    def _on_ready(self, reply) -> None:
        try:
            data = bytes(reply.readAll())
            if data and self._file is not None:
                self._file.write(data)
        except Exception:
            self.cancel()

    def _cleanup(self) -> None:
        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None
        self._reply = None

    def _on_finished(self, reply) -> None:
        self._cleanup()
        try:
            status = reply.attribute(
                QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if (self._cancelled
                    or reply.error() == QNetworkReply.NetworkError.OperationCanceledError):
                if self._part is not None:
                    try:
                        self._part.unlink()
                    except Exception:
                        pass
                self.failed.emit("更新已取消")
                reply.deleteLater()
                return
            if reply.error() != QNetworkReply.NetworkError.NoError or (
                    status is not None and int(status) >= 400):
                self.failed.emit(
                    f"更新下载失败（HTTP {status or '网络错误'}）：{reply.errorString()}")
                reply.deleteLater()
                return
            digest = hashlib.sha256()
            with self._part.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            if self._expected_sha and digest.hexdigest() != self._expected_sha:
                self.failed.emit("更新文件校验失败（SHA-256 不一致）")
                try:
                    self._part.unlink()
                except Exception:
                    pass
                reply.deleteLater()
                return
            os.replace(self._part, self._dest)
            self.finished.emit(str(self._dest))
        except Exception as exc:
            self.failed.emit(f"更新文件处理失败：{exc}")
        finally:
            try:
                reply.deleteLater()
            except Exception:
                pass


def should_auto_check() -> bool:
    """启动时最多每 6 小时检查一次。"""
    state = load_update_state()
    last = float(state.get("last_check") or 0)
    return not last or time.time() - last >= 6 * 3600


def is_dismissed(version: str) -> bool:
    state = load_update_state()
    if str(state.get("dismissed_version") or "") != str(version):
        return False
    return time.time() - float(state.get("dismissed_at") or 0) < 12 * 3600


def mark_checked(version: str = "") -> None:
    state = load_update_state()
    state["last_check"] = time.time()
    if version:
        state["latest_version"] = version
    save_update_state(state)


def mark_dismissed(version: str) -> None:
    state = load_update_state()
    state["dismissed_version"] = str(version)
    state["dismissed_at"] = time.time()
    save_update_state(state)
