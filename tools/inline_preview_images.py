# -*- coding: utf-8 -*-
"""把 assets/char 下的六套立绘内联进 preview.html，并同步 deploy 预览。

换了立绘之后跑一次：
  python tools/inline_preview_images.py

预览页按 440px 宽（封面相框的 2x）压一份 JPEG 再 base64，
这样双击 preview.html 也能出卡片（data URL 不会污染 canvas）。
"""
import base64
import io
import os
import re
import shutil
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "preview.html")
DEPLOY = os.path.join(ROOT, "deploy", "public", "index.html")
MOODS = ["normal", "shy", "happy", "excited", "love"]
WIDTH = 440

# 主题值与 config/character.js 的 THEMES 保持一致
THEMES = {
    "peach": dict(page="#f3edf0", bg1="#ffeaf1", bg2="#ffd6e4", bg3="#ffe0cf", accent="#e8556e", accent2="#ff8fb0", accentDeep="#c2185b", mid="#b0395c", border="#ffc9d4", borderSoft="#ffd6e2", tint="#ffe3ec", tint2="#ffb0c6", opt1="#fff3f6", opt2="#ffe6ee", shadow="232,85,110", shadow2="238,107,122", frameBg="#ffe9ef"),
    "lemon": dict(page="#eef0f8", bg1="#edf1ff", bg2="#dfe3ff", bg3="#e4ecff", accent="#5b6ee8", accent2="#93a5ff", accentDeep="#3b4bc0", mid="#4b559c", border="#c9d2ff", borderSoft="#dde3ff", tint="#e0e5ff", tint2="#a9b6ff", opt1="#f2f4ff", opt2="#e2e8ff", shadow="91,110,232", shadow2="98,116,230", frameBg="#e8ecff"),
    "pomelo": dict(page="#faf1e6", bg1="#fff3e2", bg2="#ffe0bb", bg3="#ffe8cd", accent="#e8933e", accent2="#ffbe6b", accentDeep="#b05f14", mid="#a8702e", border="#ffd9a8", borderSoft="#ffe3bd", tint="#ffedd2", tint2="#ffc97e", opt1="#fff8ee", opt2="#ffefd6", shadow="232,147,62", shadow2="235,150,70", frameBg="#fff0d8"),
    "stream": dict(page="#eef2f5", bg1="#edf4f9", bg2="#d8e6f0", bg3="#e3edf4", accent="#4a7fa8", accent2="#7fb3d8", accentDeep="#2d5a80", mid="#3f6a8c", border="#bcd6e8", borderSoft="#d5e5f0", tint="#ddebf5", tint2="#9dc4e0", opt1="#f2f8fb", opt2="#e0edf6", shadow="74,127,168", shadow2="84,136,176", frameBg="#e8f1f7"),
    "ink": dict(page="#eff2ec", bg1="#eef4e9", bg2="#dce9d4", bg3="#e6eedd", accent="#3e7c5b", accent2="#6fae8c", accentDeep="#26543e", mid="#3d6b52", border="#bcd8c7", borderSoft="#d5e8dc", tint="#dfe9e1", tint2="#94c4a8", opt1="#f3f8f4", opt2="#e3f0e7", shadow="62,124,91", shadow2="72,133,99", frameBg="#ecf3ee"),
    "flame": dict(page="#f9ebe6", bg1="#ffeee7", bg2="#ffc2ac", bg3="#ffd0bd", accent="#e8452e", accent2="#ff7a5c", accentDeep="#b02a18", mid="#a83c2c", border="#ffc4b8", borderSoft="#ffd6cb", tint="#ffe0d8", tint2="#ff9d84", opt1="#fff5f2", opt2="#ffe4db", shadow="232,69,46", shadow2="236,80,58", frameBg="#ffefe9"),
}

SETS = [
    ("girl", "小桃", "女生", "👧", "assets/char", "peach"),
    ("girl2", "星柠", "星夜", "🌟", "assets/char/girl2", "lemon"),
    ("girl3", "柚茶", "元气", "🍊", "assets/char/girl3", "pomelo"),
    ("boy", "小川", "男生", "👦", "assets/char/male", "stream"),
    ("boy2", "墨白", "文艺", "🍃", "assets/char/male2", "ink"),
    ("boy3", "炎阳", "热血", "🔥", "assets/char/male3", "flame"),
]


def img_b64(path):
    im = Image.open(path).convert("RGB")
    im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def theme_js(theme):
    pairs = ", ".join("%s: '%s'" % (key, value) for key, value in theme.items())
    return "theme: { " + pairs + " }"


def build_block():
    blocks = []
    for key, name, label, avatar, rel, theme_key in SETS:
        entries = []
        for mood in MOODS:
            path = os.path.join(ROOT, rel, mood + ".jpg")
            if not os.path.exists(path):
                raise SystemExit("缺少立绘: " + path)
            entries.append("    %s: '%s'" % (mood, img_b64(path)))
            print("%s/%s  %dKB" % (key, mood, os.path.getsize(path) // 1024))
        images = ",\n".join(entries)
        blocks.append(
            "  %s: {\n    name: '%s', label: '%s', avatar: '%s',\n    %s,\n    images: {\n%s\n    }\n  }"
            % (key, name, label, avatar, theme_js(THEMES[theme_key]), images)
        )
    return "const CHAR_SETS = {\n" + ",\n".join(blocks) + "\n};"


def replace_sets(path, block):
    src = open(path, encoding="utf-8").read()
    new, count = re.subn(
        r"const CHAR_SETS = \{.*?\n\};",
        lambda _m: block,
        src,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise SystemExit("CHAR_SETS 块没匹配上: " + path)
    # 旧预览把卡片立绘写死在已删除的 IMG 上，卡片会直接抛错
    new = new.replace("im.src=IMG.love;", "im.src=currentImages().love;")
    open(path, "w", encoding="utf-8").write(new)
    print(path, "->", round(os.path.getsize(path) / 1024), "KB")


def main():
    block = build_block()
    replace_sets(HTML, block)
    if os.path.exists(os.path.dirname(DEPLOY)):
        shutil.copyfile(HTML, DEPLOY)
        print("synced", DEPLOY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
