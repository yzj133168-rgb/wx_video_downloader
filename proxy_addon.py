"""
微信视频号下载器 - MITM 代理嗅探模块

mitmproxy addon: 拦截微信视频号流量，提取视频下载地址。
通过 stdout 输出 JSON 格式的视频信息，供 GUI 读取。
"""
import re
import sys
import json
import threading
from datetime import datetime

from mitmproxy import http, ctx


# ============================================================
# 配置
# ============================================================

VIDEO_URL_PATTERNS = [
    r"finder.*\.video\.qq\.com",
    r"mpvideo\.qpic\.cn",
    r"snsvideo\.qpic\.cn",
    r"snsfront\.video\.qq\.com",
    r"snsfinder\.video\.qq\.com",
    r"vod\S+\.video\.qq\.com",
]

VIDEO_CONTENT_TYPES = [
    "video/mp4",
    "video/webm",
    "video/ogg",
    "video/quicktime",
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
    "audio/x-mpegurl",
]

QUALITY_MAP = {
    "20302": "720P",
    "20304": "1080P",
    "20256": "480P",
    "20257": "480P",
    "20258": "360P",
    "20260": "480P",
    "20262": "720P",
    "20264": "1080P",
    "20266": "2K",
    "20268": "4K",
}

_known_urls = set()
_lock = threading.Lock()


# ============================================================
# 工具函数
# ============================================================

def is_video_url(url: str) -> bool:
    for pat in VIDEO_URL_PATTERNS:
        if re.search(pat, url, re.IGNORECASE):
            return True
    return False


def is_video_content_type(ct: str) -> bool:
    if not ct:
        return False
    ct = ct.lower().split(";")[0].strip()
    return ct in VIDEO_CONTENT_TYPES


def extract_quality(url: str) -> str:
    for k, v in sorted(QUALITY_MAP.items(), key=lambda x: -len(x[0])):
        if k in url:
            return v
    return "未知"


def extract_video_type(url: str, ct: str) -> str:
    if "m3u8" in url.lower():
        return "m3u8"
    ct_lower = ct.lower().split(";")[0].strip() if ct else ""
    if ct_lower in ("application/vnd.apple.mpegurl", "application/x-mpegurl",
                     "audio/mpegurl", "audio/x-mpegurl"):
        return "m3u8"
    return "mp4"


def emit(info: dict):
    """输出 JSON 到 stdout，GUI 通过管道读取"""
    line = json.dumps(info, ensure_ascii=False)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def handle_video(url: str, content_type: str):
    url = url.strip()

    # 去重
    normalized = url.split("?")[0]
    with _lock:
        if normalized in _known_urls:
            return
        _known_urls.add(normalized)

    info = {
        "url": url,
        "type": extract_video_type(url, content_type),
        "quality": extract_quality(url),
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }

    ctx.log.info(
        f"[嗅探] {info['quality']} {info['type'].upper()} "
        f"- {url[:100]}..."
    )
    emit(info)


# ============================================================
# mitmproxy addon
# ============================================================

class WechatVideoSniffer:

    def response(self, flow: http.HTTPFlow):
        url = flow.request.pretty_url
        content_type = flow.response.headers.get("Content-Type", "")

        # 匹配视频 CDN 域名
        if is_video_url(url):
            handle_video(url, content_type)
            return

        # 响应 Content-Type 匹配
        if is_video_content_type(content_type):
            handle_video(url, content_type)
            return

        # m3u8 地址匹配
        if "m3u8" in url.lower():
            handle_video(url, content_type)
            return

    def responseheaders(self, flow: http.HTTPFlow):
        """在响应体到达前识别 m3u8"""
        url = flow.request.pretty_url
        content_type = flow.response.headers.get("Content-Type", "")
        if "m3u8" in url.lower() and is_video_content_type(content_type):
            handle_video(url, content_type)

    def done(self):
        ctx.log.info("[嗅探] 代理停止")


addons = [WechatVideoSniffer()]
