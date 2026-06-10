"""
微信视频号下载器 - 工具函数
"""
import os
import re
import json
import hashlib
from pathlib import Path
from datetime import datetime


# 视频 CDN 域名特征关键词
VIDEO_URL_PATTERNS = [
    r"finder.*\.video\.qq\.com",
    r"mpvideo\.qpic\.cn",
    r"snsvideo\.qpic\.cn",
    r"finder\.video\.qq\.com",
    r"finderassistancea\.video\.qq\.com",
    r"snsfront\.video\.qq\.com",
    r"snsfinder\.video\.qq\.com",
    r"\d+/\d+/\S+\.mp4",
    r"vod\S+\.video\.qq\.com",
    r"finder\.video\.qq\.com/\d+/\S+\.mp4",
]

# 视频资源 Content-Type
VIDEO_CONTENT_TYPES = [
    "video/mp4",
    "video/webm",
    "video/ogg",
    "video/quicktime",
    "video/x-flv",
    "video/x-msvideo",
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
    "audio/x-mpegurl",
]

M3U8_CONTENT_TYPES = [
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
    "audio/x-mpegurl",
]


def is_video_url(url: str) -> bool:
    """检查 URL 是否匹配视频 CDN 地址"""
    for pattern in VIDEO_URL_PATTERNS:
        if re.search(pattern, url, re.IGNORECASE):
            return True
    return False


def is_m3u8_url(url: str) -> bool:
    """检查 URL 是否是 m3u8 播放列表"""
    return url.lower().endswith(".m3u8") or "m3u8" in url.lower()


def is_mp4_url(url: str) -> bool:
    """检查 URL 是否是 mp4 直链"""
    # 去掉查询参数再检查
    path = url.split("?")[0]
    return path.lower().endswith(".mp4")


def is_video_response(content_type: str) -> bool:
    """检查响应头中的 Content-Type 是否为视频"""
    if not content_type:
        return False
    ct = content_type.lower().split(";")[0].strip()
    return ct in VIDEO_CONTENT_TYPES


def extract_video_info(url: str, content_type: str = "") -> dict:
    """从 URL 提取视频信息"""
    info = {
        "url": url,
        "type": "unknown",
        "quality": "未知",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    if is_m3u8_url(url) or (
        content_type and content_type.lower() in M3U8_CONTENT_TYPES
    ):
        info["type"] = "m3u8"
    elif is_mp4_url(url) or (
        content_type and "video/mp4" in content_type.lower()
    ):
        info["type"] = "mp4"
    else:
        info["type"] = "mp4"  # 默认按 mp4 处理

    # 尝试提取画质信息
    quality_map = {
        "20302": "720P",
        "20304": "1080P",
        "20256": "480P",
        "20257": "480P",
        "20258": "360P",
        "20260": "480P",
        "20262": "720P",
        "20264": "1080P",
        "20266": "2K",
    }
    for key, q in quality_map.items():
        if key in url:
            info["quality"] = q
            break

    # 提取 spec 参数
    spec_match = re.search(r"[?&]spec=(\w+)", url)
    if spec_match:
        info["spec"] = spec_match.group(1)

    return info


def sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    illegal = r'[<>:"/\\|?*\x00-\x1f]'
    name = re.sub(illegal, "_", name)
    name = name.strip().strip(".")
    if not name:
        name = "video"
    return name


def get_download_dir() -> str:
    """获取下载目录"""
    desktop = Path.home() / "Desktop"
    download_dir = desktop / "微信视频号下载"
    download_dir.mkdir(parents=True, exist_ok=True)
    return str(download_dir)


def generate_filename(
    url: str, quality: str = "", prefix: str = "wechat_video"
) -> str:
    """根据 URL 生成下载文件名"""
    # 从 URL 提取唯一 ID
    url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if quality:
        return f"{prefix}_{quality}_{timestamp}_{url_hash}.mp4"
    return f"{prefix}_{timestamp}_{url_hash}.mp4"


def save_url_list(urls: list, filepath: str = None):
    """保存 URL 列表到文件"""
    if filepath is None:
        download_dir = get_download_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(download_dir, f"urls_{timestamp}.txt")

    with open(filepath, "w", encoding="utf-8") as f:
        for url in urls:
            f.write(url + "\n")

    return filepath


def load_url_list(filepath: str) -> list:
    """从文件加载 URL 列表"""
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]
