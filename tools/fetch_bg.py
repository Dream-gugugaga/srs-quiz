# -*- coding: utf-8 -*-
"""抓 Bing 每日壁纸 → 裁成手机竖屏 WebP → 写清单。

用法（抓最近 3 天，输出到 app/assets/bg/daily/）：
    python tools/fetch_bg.py --days 3

只抓今天：
    python tools/fetch_bg.py

这张图放在仓库里、由 GitHub Pages 直接提供，
所以页面不需要跨域请求第三方，也不会被防盗链影响。
"""
import argparse
import io
import json
import pathlib
import sys
import urllib.parse
import urllib.request

from PIL import Image, ImageFilter, ImageStat

ROOT = pathlib.Path(__file__).resolve().parent.parent

# 本地开发目录是 app/assets/...，线上仓库（quiz-site）直接是 assets/...
DEFAULT_OUT = (ROOT / "app" / "assets" / "bg" / "daily") if (ROOT / "app").exists() \
    else (ROOT / "assets" / "bg" / "daily")
OUT_DIR = DEFAULT_OUT
API = "https://www.bing.com/HPImageArchive.aspx?format=js&idx={idx}&n=1&mkt=zh-CN"

W, H = 1080, 1920           # 目标尺寸（9:19.5）
MIN_LUMA, MAX_LUMA = 45, 200  # 太黑/太白的图直接跳过
MIN_CONTRAST = 18.0           # 标准差，太低说明是纯色/雾图
QUALITY = 78
KEEP = 30                     # 清单里最多留几天的图


def fetch_json(idx):
    req = urllib.request.Request(API.format(idx=idx), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_image(urlbase):
    url = "https://www.bing.com" + urlbase + "_UHD.jpg&pid=hp&w=1920&h=1080&rs=1"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def crop_portrait(im):
    """从横图里取中间竖条，再放大到 W×H。"""
    sw, sh = im.size
    target_ratio = W / H
    cw = int(round(sh * target_ratio))       # 以高度为准取宽
    if cw > sw:
        cw = sw
    ch = int(round(cw / target_ratio))
    left = (sw - cw) // 2
    top = int((sh - ch) * 0.42)              # 稍微偏上，风景的地平线通常在中间偏上
    box = (left, max(0, top), left + cw, max(0, top) + ch)
    im = im.crop(box)
    im = im.resize((W, H), Image.LANCZOS)
    return im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=3))


def quality_ok(im):
    g = im.convert("L")
    st = ImageStat.Stat(g)
    mean, std = st.mean[0], st.stddev[0]
    if not (MIN_LUMA <= mean <= MAX_LUMA):
        return False, "亮度 %.0f 不在 %d~%d" % (mean, MIN_LUMA, MAX_LUMA)
    if std < MIN_CONTRAST:
        return False, "对比度 %.1f 太低" % std
    return True, "亮度 %.0f / 对比度 %.1f" % (mean, std)


def read_manifest():
    p = OUT_DIR / "index.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=1, help="抓最近几天（1 = 只抓今天）")
    ap.add_argument("--keep", type=int, default=KEEP)
    ap.add_argument("--out", default="", help="输出目录（默认自动识别 app/assets 或 assets）")
    args = ap.parse_args()

    global OUT_DIR
    if args.out:
        OUT_DIR = pathlib.Path(args.out).resolve()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    entries = read_manifest()
    have = {e["date"] for e in entries}
    added = 0

    for idx in range(args.days):
        meta = fetch_json(idx)["images"][0]
        date = meta["startdate"]
        if date in have:
            print("[skip] %s 已有" % date)
            continue
        try:
            im = fetch_image(meta["urlbase"])
            im = crop_portrait(im)
            ok, why = quality_ok(im)
            if not ok:
                print("[skip] %s %s" % (date, why))
                continue
            name = "%s.webp" % date
            im.save(OUT_DIR / name, "WEBP", quality=QUALITY, method=6)
            kb = (OUT_DIR / name).stat().st_size / 1024
            entries.append({
                "date": date,
                "file": name,
                "credit": meta.get("copyright", ""),
                "link": meta.get("copyrightlink", ""),
                "w": W, "h": H,
            })
            have.add(date)
            added += 1
            print("[ok] %s %.0fKB %s" % (date, kb, why))
        except Exception as e:
            print("[fail] %s %s" % (date, e))

    entries.sort(key=lambda e: e["date"], reverse=True)
    keep = entries[: args.keep]
    for old in entries[args.keep:]:
        f = OUT_DIR / old["file"]
        if f.exists():
            f.unlink()
    (OUT_DIR / "index.json").write_text(
        json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("清单：%d 张（新增 %d）" % (len(keep), added))


if __name__ == "__main__":
    sys.exit(main())
