# -*- coding: utf-8 -*-
"""把角色成图裁成小程序立绘规格（720×1021 JPEG）。

生成不在这个脚本里，也不在仓库里放任何密钥。
当前画风是日漫电影感插画（柔光、少量棱镜高光、半身肖像），不是平涂赛璐璐，也不是韩漫厚涂。
每个角色先出一张 normal 基准图，再用这张图做参考，只改表情得到
shy / happy / excited / love。衣服、发型、背景和光照保持同一套。

成图文件名：{角色id}-{表情}.jpg
  xiaotao   → assets/char/            小桃
  xingning  → assets/char/girl2/      星柠
  youcha    → assets/char/girl3/      柚茶
  xiaochuan → assets/char/male/       小川
  mobai     → assets/char/male2/      墨白
  yanyang   → assets/char/male3/      炎阳

用法：
  python tools/process_portraits.py --src /path/to/masters
裁完后跑 python tools/inline_preview_images.py 刷新预览。
"""
import argparse
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = (720, 1021)
MOODS = ("normal", "shy", "happy", "excited", "love")
CHARACTERS = (
    ("xiaotao", "assets/char"),
    ("xingning", "assets/char/girl2"),
    ("youcha", "assets/char/girl3"),
    ("xiaochuan", "assets/char/male"),
    ("mobai", "assets/char/male2"),
    ("yanyang", "assets/char/male3"),
)


def to_frame(im):
    im = im.convert("RGB")
    w, h = im.size
    target_ratio = TARGET[0] / TARGET[1]
    if w / h > target_ratio:
        nw = round(h * target_ratio)
        left = (w - nw) // 2
        im = im.crop((left, 0, left + nw, h))
    else:
        nh = round(w / target_ratio)
        top = (h - nh) // 2
        im = im.crop((0, top, w, top + nh))
    return im.resize(TARGET, Image.LANCZOS)


def find_master(src, char_id, mood):
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        path = os.path.join(src, char_id + "-" + mood + ext)
        if os.path.exists(path):
            return path
    return None


def main():
    parser = argparse.ArgumentParser(description="裁立绘到 720×1021")
    parser.add_argument("--src", required=True, help="成图目录，文件名 {id}-{mood}.jpg")
    parser.add_argument("--quality", type=int, default=84)
    args = parser.parse_args()
    src = os.path.abspath(args.src)
    if not os.path.isdir(src):
        print("找不到成图目录:", src, file=sys.stderr)
        return 1
    done = missing = 0
    for char_id, rel in CHARACTERS:
        out_dir = os.path.join(ROOT, rel)
        os.makedirs(out_dir, exist_ok=True)
        for mood in MOODS:
            master = find_master(src, char_id, mood)
            dst = os.path.join(out_dir, mood + ".jpg")
            if not master:
                print("  缺少", char_id + "-" + mood)
                missing += 1
                continue
            frame = to_frame(Image.open(master))
            frame.save(dst, "JPEG", quality=args.quality, optimize=True, progressive=True)
            done += 1
            print(f"  {rel}/{mood}.jpg  {os.path.getsize(dst) / 1024:.0f}KB  <- {os.path.basename(master)}")
    print(f"完成 {done} 张，缺少 {missing} 张")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
