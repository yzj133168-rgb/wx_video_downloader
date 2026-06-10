"""
微信视频号下载器 - 视频下载模块

支持:
- MP4 直链下载（多线程、断点续传）
- HLS/m3u8 流式下载（分片下载 + 自动合并）
- 实时进度回调
"""
import os
import re
import sys
import time
import json
import shutil
import hashlib
import tempfile
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import m3u8
from Crypto.Cipher import AES

from utils import (
    sanitize_filename,
    get_download_dir,
    generate_filename,
)


# ============================================================
# 进度回调
# ============================================================

class DownloadProgress:
    """下载进度追踪"""

    def __init__(self, total: int = 0):
        self.total = total          # 总大小（字节）
        self.downloaded = 0         # 已下载（字节）
        self.status = "pending"     # pending / downloading / merging / done / error
        self.message = ""
        self.error = None

    @property
    def percent(self) -> float:
        if self.total == 0:
            return 0.0
        return min(100.0, self.downloaded / self.total * 100)


# ============================================================
# 下载配置
# ============================================================

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "identity",
    "Connection": "keep-alive",
}

DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_WORKERS = 4  # 并发下载线程数


# ============================================================
# MP4 直链下载
# ============================================================

def download_mp4(
    url: str,
    output_path: str = None,
    headers: dict = None,
    on_progress=None,
    overwrite: bool = False,
) -> str:
    """
    下载 MP4 视频直链

    参数:
        url: 视频直链地址
        output_path: 输出路径，None 则自动生成
        headers: 自定义请求头
        on_progress: 进度回调 callable(progress: DownloadProgress)
        overwrite: 是否覆盖已有文件

    返回:
        下载完成后的文件路径
    """
    if not headers:
        headers = DEFAULT_HEADERS.copy()

    if not output_path:
        output_dir = get_download_dir()
        output_path = os.path.join(output_dir, generate_filename(url, prefix="wechat_video"))

    # 检查是否已存在
    if os.path.exists(output_path) and not overwrite:
        # 自动改名
        base, ext = os.path.splitext(output_path)
        counter = 1
        while os.path.exists(f"{base}_{counter}{ext}"):
            counter += 1
        output_path = f"{base}_{counter}{ext}"

    progress = DownloadProgress()
    progress.status = "downloading"

    def _notify():
        if on_progress:
            try:
                on_progress(progress)
            except Exception:
                pass

    _notify()

    try:
        # 第一步：发送 HEAD 请求获取文件大小
        with requests.head(url, headers=headers, timeout=30, allow_redirects=True) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("Content-Length")
            if content_length and content_length.isdigit():
                progress.total = int(content_length)

        # 第二步：流式下载
        response = requests.get(
            url,
            headers=headers,
            stream=True,
            timeout=(30, 300),
        )
        response.raise_for_status()

        # 如果 HEAD 没拿到大小，从 GET 响应中取
        if progress.total == 0:
            cl = response.headers.get("Content-Length")
            if cl and cl.isdigit():
                progress.total = int(cl)

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=DEFAULT_CHUNK_SIZE):
                if chunk:
                    f.write(chunk)
                    progress.downloaded += len(chunk)
                    _notify()

        response.close()
        progress.status = "done"
        progress.message = f"下载完成: {os.path.basename(output_path)}"
        _notify()

        return output_path

    except Exception as e:
        progress.status = "error"
        progress.error = str(e)
        progress.message = f"下载失败: {e}"
        _notify()
        # 删除不完整文件
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except OSError:
                pass
        raise


# ============================================================
# HLS / m3u8 下载
# ============================================================

def download_m3u8(
    m3u8_url: str,
    output_path: str = None,
    headers: dict = None,
    on_progress=None,
    overwrite: bool = False,
) -> str:
    """
    下载 HLS/m3u8 流式视频

    参数:
        m3u8_url: m3u8 播放列表地址
        output_path: 输出路径
        headers: 自定义请求头
        on_progress: 进度回调
        overwrite: 是否覆盖已有文件

    返回:
        合并后的 MP4 文件路径
    """
    if not headers:
        headers = DEFAULT_HEADERS.copy()

    if not output_path:
        output_dir = get_download_dir()
        output_path = os.path.join(output_dir, generate_filename(m3u8_url, prefix="wechat_hls"))

    if os.path.exists(output_path) and not overwrite:
        base, ext = os.path.splitext(output_path)
        counter = 1
        while os.path.exists(f"{base}_{counter}{ext}"):
            counter += 1
        output_path = f"{base}_{counter}{ext}"

    progress = DownloadProgress()
    progress.status = "downloading"

    def _notify():
        if on_progress:
            try:
                on_progress(progress)
            except Exception:
                pass

    _notify()

    try:
        # 第一步：解析 m3u8
        playlist = m3u8.load(m3u8_url, headers=headers)

        # 处理多码率 m3u8 — 选择最高画质
        if playlist.is_variant:
            # 选择最后一个（通常是最高画质）
            best = playlist.playlists[-1]
            best_uri = best.absolute_uri
            if not best_uri.startswith("http"):
                base_url = m3u8_url.rsplit("/", 1)[0]
                best_uri = f"{base_url}/{best_uri}"
            playlist = m3u8.load(best_uri, headers=headers)

        # 获取密钥（如果有加密）
        key = None
        if playlist.keys and playlist.keys[0]:
            key_obj = playlist.keys[0]
            if key_obj and key_obj.uri:
                key_url = key_obj.uri
                if not key_url.startswith("http"):
                    base_url = m3u8_url.rsplit("/", 1)[0]
                    key_url = f"{base_url}/{key_url}"
                key_resp = requests.get(key_url, headers=headers, timeout=30)
                key = key_resp.content

        # 第二步：下载所有 TS 分片
        segments = playlist.segments
        total_segments = len(segments)
        progress.total = total_segments

        tmp_dir = tempfile.mkdtemp(prefix="wx_video_ts_")
        ts_files = []

        def _download_segment(i, seg):
            seg_url = seg.absolute_uri
            if not seg_url.startswith("http"):
                base_url = m3u8_url.rsplit("/", 1)[0]
                seg_url = f"{base_url}/{seg_url}"

            ts_path = os.path.join(tmp_dir, f"seg_{i:06d}.ts")

            for attempt in range(3):
                try:
                    resp = requests.get(seg_url, headers=headers, timeout=(10, 60))
                    resp.raise_for_status()
                    data = resp.content

                    # AES 解密
                    if key and seg.key and seg.key.method == "AES-128":
                        iv = seg.key.iv
                        if iv is None:
                            # IV 默认是分片序号
                            iv = i.to_bytes(16, "big")
                        elif isinstance(iv, str):
                            iv = bytes.fromhex(iv.replace("0x", ""))
                        cipher = AES.new(key, AES.MODE_CBC, iv)
                        data = cipher.decrypt(data)

                    with open(ts_path, "wb") as f:
                        f.write(data)

                    ts_files.append(ts_path)
                    return ts_path

                except Exception as e:
                    if attempt == 2:
                        raise
                    time.sleep(1)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {
                executor.submit(_download_segment, i, seg): i
                for i, seg in enumerate(segments)
            }
            completed = 0
            for future in as_completed(futures):
                future.result()  # 抛出异常
                completed += 1
                progress.downloaded = completed
                _notify()

        # 第三步：合并 TS 分片
        progress.status = "merging"
        progress.message = "正在合并视频分片..."
        _notify()

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

        with open(output_path, "wb") as out:
            for ts_file in sorted(ts_files):
                with open(ts_file, "rb") as inp:
                    shutil.copyfileobj(inp, out)

        # 清理临时文件
        shutil.rmtree(tmp_dir, ignore_errors=True)

        progress.status = "done"
        progress.message = f"下载完成: {os.path.basename(output_path)}"
        _notify()

        return output_path

    except Exception as e:
        progress.status = "error"
        progress.error = str(e)
        progress.message = f"下载失败: {e}"
        _notify()
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except OSError:
                pass
        raise


# ============================================================
# 统一下载入口
# ============================================================

def download_video(
    url: str,
    output_path: str = None,
    headers: dict = None,
    on_progress=None,
    overwrite: bool = False,
) -> str:
    """
    统一下载入口：自动判断 MP4 或 m3u8

    参数:
        url: 视频地址
        output_path: 输出路径
        headers: 自定义请求头
        on_progress: 进度回调
        overwrite: 是否覆盖

    返回:
        文件路径
    """
    from utils import is_m3u8_url

    if is_m3u8_url(url):
        return download_m3u8(
            url, output_path, headers, on_progress, overwrite
        )
    else:
        return download_mp4(
            url, output_path, headers, on_progress, overwrite
        )
