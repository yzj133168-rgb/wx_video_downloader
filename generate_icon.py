"""
生成应用图标 — 视频下载主题
输出: app_icon.ico (多尺寸)
"""
from PIL import Image, ImageDraw, ImageFont

SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = size * 0.1
    s = size - margin * 2

    # 圆角矩形背景 (深蓝)
    r = int(size * 0.18)
    draw.rounded_rectangle(
        [margin, margin, margin + s, margin + s],
        radius=r,
        fill=(29, 76, 154, 255),
    )

    # 箭头 (下载符号) — 白色
    cx, cy = size / 2, size * 0.55
    ah = size * 0.22  # 箭头高度
    aw = size * 0.12  # 箭头半宽
    pts = [
        (cx, cy + ah),
        (cx - aw * 2, cy),
        (cx - aw * 0.7, cy),
        (cx - aw * 0.7, cy - ah * 0.7),
        (cx + aw * 0.7, cy - ah * 0.7),
        (cx + aw * 0.7, cy),
        (cx + aw * 2, cy),
    ]
    draw.polygon(pts, fill=(255, 255, 255, 255))

    # 底座矩形
    bw = size * 0.45
    bh = size * 0.07
    bx = cx - bw
    by = cy + ah * 1.35
    draw.rounded_rectangle(
        [bx, by, bx + bw * 2, by + bh],
        radius=int(size * 0.03),
        fill=(255, 255, 255, 255),
    )

    # 播放三角 (右上角小点缀)
    ts = size * 0.1
    tx, ty = size * 0.28, size * 0.24
    draw.polygon(
        [
            (tx, ty),
            (tx + ts * 1.2, ty + ts * 0.6),
            (tx, ty + ts * 1.2),
        ],
        fill=(0, 200, 100, 220),
    )

    return img


def main():
    images = []
    for s in SIZES:
        im = draw_icon(s)
        images.append(im)

    path = "/sessions/affectionate-nifty-turing/mnt/微信视频号助手/wx_video_downloader/app_icon.ico"
    images[0].save(
        path,
        format="ICO",
        sizes=[(s, s) for s in SIZES],
        append_images=images[1:],
    )
    print(f"图标已保存: {path}")


if __name__ == "__main__":
    main()
