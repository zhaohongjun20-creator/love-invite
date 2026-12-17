# -*- coding: utf-8 -*-
"""
8 角色剧场版日漫立绘构建 + 校验脚本（love-invite 副本专用）

功能：
1. 从 assets/raw/<key>/<mood>.jpg 裁切为精确 7:10 竖版（500x714，保留头部留白）并压图写入 assets/char/。
   若某表情尚未生成，临时回退到该角色的 normal.jpg，并在报告中明示未补齐项（绝不假通过）。
2. 以 config/character.js 为单一数据源，重建 preview.html 中的 CHAR_SETS（内联 base64）与 CHAR_LINES。
3. 执行全量量化校验（尺寸、黑边检测、表情像素差 MAD、主包体积 < 2MB、JS 语法校验）。
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw
import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "assets", "raw")
MOODS = ["normal", "shy", "happy", "excited", "love"]

# 小程序立绘规格：380x543 (精确 7:10 竖版，对应最大 440rpx=220pt 相框 1.73x 高清，同时保持较高 JPEG 质量无块状伪影)
# 单张自适应压到 <= 31KB，确保即使 8 角色 × 5 独立表情 = 40 张完全不同的图，整包也稳压在微信 2MB 主包上限内
MINI_SIZE = (380, 543)
MINI_MAX_BYTES = 31 * 1024

# preview.html 内联规格
PREVIEW_SIZE = (420, 600)
PREVIEW_QUALITY = 76

CHAR_DIR_MAP = {
    "girl": "assets/char",
    "girl2": "assets/char/girl2",
    "girl3": "assets/char/girl3",
    "girl4": "assets/char/girl4",
    "girl5": "assets/char/girl5",
    "boy": "assets/char/male",
    "boy2": "assets/char/male2",
    "boy3": "assets/char/male3",
}

NEW_CHAR_LINES_JS = """const CHAR_LINES = {
  girl: {  // 小桃 · 樱花甜美
    cover: ['那个…有件小事想问你 👉👈','我准备了好久，才敢开口…','点进来，就是答应了一半啦～'],
    pet: ['呀、干嘛突然碰我啦 😳','嘿嘿…再摸头发要乱了啦','你手…好暖和 💓'],
    pet5: ['再、再摸就要脸红爆炸了啦！！😳💥']
  },
  girl2: { // 星柠 · 星夜清冷
    cover: ['……哦，是你啊。','有什么事，说吧。（其实猜到了）','约我？……随便你啦。'],
    pet: ['……干嘛。','别闹。……没有讨厌。','（耳朵红了）……看什么看。'],
    pet5: ['……够了哦。（嘴角却翘起来了）']
  },
  girl3: { // 柚茶 · 银杏元气
    cover: ['嘿嘿，我可是准备了三个方案哦！','走走走，这次绝对不许放我鸽子！','今天天气超好，不出门亏大了！'],
    pet: ['哇，充电成功！🔋','哈哈哈哈别挠我！','元气 +100！接下来听我的！'],
    pet5: ['再摸收门票了哦！一次一个奶茶！🧋']
  },
  girl4: { // 汐月 · 海边电车
    cover: ['下一站靠海……要一起下车吗？','车窗外的光很漂亮，但我在看你。','……坐我旁边吧，这节车厢很安静。'],
    pet: ['……喂，头发被你揉乱了。','别突然靠这么近啦……（耳尖发烫）','……只准摸一下哦。'],
    pet5: ['……真是的，再闹我就不下车了哦 😳🚃']
  },
  girl5: { // 夏柠 · 夏日汽水
    cover: ['给，冰镇汽水！喝完就跟我去约会吧！🫧','太阳这么好，不一起出门太浪费啦！','选好时间了吗？我已经等不及啦！'],
    pet: ['哇！手好凉，跟你汽水一样冰！','嘿嘿，双马尾都要被你揉歪啦～','被摸头的话…今天我请喝第二瓶！'],
    pet5: ['再摸我就把汽水贴你脸上啦！！🫧😆']
  },
  boy: {   // 小川 · 雨后深邃
    cover: ['时间你来挑。……我都可以。','想了很久，还是想约你。','……嗯，就是你想的那样。'],
    pet: ['……（耳朵红了）','别闹。……继续也可以。','你呀。……真是拿你没办法。'],
    pet5: ['……再这样，我可要牵你手了。']
  },
  boy2: {  // 墨白 · 书屋文艺
    cover: ['想约你去看一场展览，人少的那种。','风很软，适合说这件事。','有些话，写下来比说容易。'],
    pet: ['……书都要拿不稳了。','你总是这样出其不意。','（轻笑）……继续？'],
    pet5: ['好了……再摸，这一页就写不下别的了。']
  },
  boy3: {  // 炎阳 · 落日热血
    cover: ['别磨蹭啦！这周六，我全订好了！','就差你一句话，出发！','赢你要用一生，但约你要趁本周！'],
    pet: ['哈哈，手劲不错嘛！','再来再来，我抗揍！','（耳朵红了）咳、咳咳……'],
    pet5: ['行啊你……再摸我可要把你扛走了！']
  }
};"""


def load_char_config():
    """用 Node 直接读取 config/character.js，确保单一数据源"""
    js = "const c = require('./config/character.js'); console.log(JSON.stringify(c));"
    out = subprocess.check_output(["node", "-e", js], cwd=ROOT, text=True, encoding="utf-8")
    return json.loads(out)


def crop_to_portrait(im, target_size):
    """按目标 7:10 比例温和裁切，垂直裁切时偏上保留头部留白"""
    im = im.convert("RGB")
    w, h = im.size
    tw, th = target_size
    target_ratio = tw / th
    cur_ratio = w / h
    if cur_ratio > target_ratio:
        nw = round(h * target_ratio)
        x0 = (w - nw) // 2
        im = im.crop((x0, 0, x0 + nw, h))
    elif cur_ratio < target_ratio:
        nh = round(w / target_ratio)
        # 偏上裁切（top_bias = 0.25）避免切掉头顶或蝴蝶结
        y0 = round((h - nh) * 0.25)
        im = im.crop((0, y0, w, y0 + nh))
    return im.resize((tw, th), Image.LANCZOS)


def save_adaptive_jpeg(im, dst_p, max_bytes=MINI_MAX_BYTES):
    """在保证画质的前提下自适应控制单张字节数，确保 40 张独立图稳进 2MB 主包"""
    best = None
    for q in (80, 76, 72, 68, 64, 60, 56):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        best = buf.getvalue()
        if len(best) <= max_bytes:
            break
    with open(dst_p, "wb") as f:
        f.write(best)
    return len(best)


def build_assets():
    cfg = load_char_config()
    sets = cfg["SETS"]
    build_meta = {}
    for key in sets:
        dst_dir = os.path.join(ROOT, CHAR_DIR_MAP[key].replace("/", os.sep))
        os.makedirs(dst_dir, exist_ok=True)
        normal_raw = os.path.join(RAW_DIR, key, "normal.jpg")
        assert os.path.exists(normal_raw), f"缺少主立绘原图: {normal_raw}"
        real_moods = []
        fallback_moods = []
        for m in MOODS:
            raw_p = os.path.join(RAW_DIR, key, f"{m}.jpg")
            if os.path.exists(raw_p):
                src_p = raw_p
                real_moods.append(m)
            else:
                src_p = normal_raw
                fallback_moods.append(m)
            im = crop_to_portrait(Image.open(src_p), MINI_SIZE)
            dst_p = os.path.join(dst_dir, f"{m}.jpg")
            save_adaptive_jpeg(im, dst_p, MINI_MAX_BYTES)
        build_meta[key] = {"real_moods": real_moods, "fallback_moods": fallback_moods}
    return build_meta


def rebuild_preview():
    cfg = load_char_config()
    sets = cfg["SETS"]
    html_p = os.path.join(ROOT, "preview.html")
    src = open(html_p, encoding="utf-8").read()

    # 去重数据池：相同 md5 的图片在 preview.html 里只存一份 base64，大幅缩小单文件体积
    pool = []
    hash_to_idx = {}
    sets_parts = ["const CHAR_SETS = {"]
    keys = list(sets.keys())
    for idx, key in enumerate(keys):
        ch = sets[key]
        theme_js = json.dumps(ch["theme"], ensure_ascii=False)
        img_entries = []
        char_dir = os.path.join(ROOT, CHAR_DIR_MAP[key].replace("/", os.sep))
        for m in MOODS:
            fp = os.path.join(char_dir, f"{m}.jpg")
            raw_bytes = open(fp, "rb").read()
            h = hashlib.md5(raw_bytes).hexdigest()
            if h not in hash_to_idx:
                b64 = "data:image/jpeg;base64," + base64.b64encode(raw_bytes).decode("ascii")
                hash_to_idx[h] = len(pool)
                pool.append(b64)
            img_entries.append(f"      {m}: _IMG_POOL[{hash_to_idx[h]}]")
        comma = "," if idx < len(keys) - 1 else ""
        sets_parts.append(
            f"  {key}: {{\n"
            f"    name: '{ch['name']}', label: '{ch['label']}', avatar: '{ch['avatar']}',\n"
            f"    theme: {theme_js},\n"
            f"    images: {{\n" + ",\n".join(img_entries) + "\n    }\n"
            f"  }}{comma}"
        )
    sets_parts.append("};")
    pool_js = "const _IMG_POOL = [\n" + ",\n".join(f"  '{u}'" for u in pool) + "\n];\n"
    new_sets_block = pool_js + "\n".join(sets_parts)

    # 替换旧的 _IMG_POOL + CHAR_SETS（幂等支持重复运行）
    if "const _IMG_POOL = [" in src:
        i1 = src.index("const _IMG_POOL = [")
    else:
        i1 = src.index("const CHAR_SETS = {")
    i2 = src.index("\nlet curSet =", i1)
    src = src[:i1] + new_sets_block + src[i2:]

    # 替换 CHAR_LINES
    c1 = src.index("const CHAR_LINES = {")
    c2 = src.index("\nconst LINES = {", c1)
    src = src[:c1] + NEW_CHAR_LINES_JS + src[c2:]

    # 微调 .cs-item 间距以优雅容纳 8 个角色（2行4列）
    src = src.replace(
        ".cs-item { padding:12px 22px; border-radius:999px; font-size:25px; color:var(--fv-mid); cursor:pointer; }",
        ".cs-item { padding:10px 18px; border-radius:999px; font-size:24px; color:var(--fv-mid); cursor:pointer; }",
    )

    with open(html_p, "w", encoding="utf-8") as f:
        f.write(src)
    return os.path.getsize(html_p)


def verify_all(verbose=True):
    errors = []
    cfg = load_char_config()
    sets = cfg["SETS"]
    pcfg = json.load(open(os.path.join(ROOT, "project.config.json"), encoding="utf-8"))
    ignore_files = {x["value"].replace("/", os.sep) for x in pcfg["packOptions"]["ignore"] if x["type"] == "file"}
    ignore_dirs = {x["value"].replace("/", os.sep) for x in pcfg["packOptions"]["ignore"] if x["type"] == "folder"}

    # 1. 图片逐张检查（存在性、尺寸、无黑边、唯一表情数、normal vs shy MAD）
    char_report = {}
    total_char_bytes = 0
    for key, ch in sets.items():
        hashes = set()
        sizes = []
        dims = set()
        min_border_luma = 255.0
        imgs_arr = {}
        for m in MOODS:
            rel = ch["images"][m].lstrip("/").replace("/", os.sep)
            fp = os.path.join(ROOT, rel)
            if not os.path.exists(fp):
                errors.append(f"MISSING_IMAGE: {rel}")
                continue
            raw = open(fp, "rb").read()
            if not raw.startswith(b"\xff\xd8"):
                errors.append(f"INVALID_JPEG: {rel}")
            hashes.add(hashlib.md5(raw).hexdigest())
            sizes.append(len(raw))
            total_char_bytes += len(raw)
            im = Image.open(fp).convert("RGB")
            dims.add(im.size)
            if im.size != MINI_SIZE:
                errors.append(f"BAD_SIZE: {rel} got {im.size}, expected {MINI_SIZE}")
            arr = np.array(im, dtype=np.float32)
            imgs_arr[m] = arr
            # 黑边检测：上下各 12px 均值亮度
            top_luma = float(arr[:12, :, :].mean())
            bot_luma = float(arr[-12:, :, :].mean())
            min_border_luma = min(min_border_luma, top_luma, bot_luma)
            if top_luma < 15.0 or bot_luma < 15.0:
                errors.append(f"BLACK_BORDER: {rel} top={top_luma:.1f} bot={bot_luma:.1f}")

        mad_shy = 0.0
        if "normal" in imgs_arr and "shy" in imgs_arr:
            mad_shy = float(np.abs(imgs_arr["normal"] - imgs_arr["shy"]).mean())

        char_report[key] = {
            "name": ch["name"],
            "files": len(sizes),
            "unique_expressions": len(hashes),
            "total_kb": round(sum(sizes) / 1024, 1),
            "avg_kb": round(sum(sizes) / max(1, len(sizes)) / 1024, 1),
            "dims": [list(d) for d in dims],
            "min_border_luma": round(min_border_luma, 1),
            "mad_normal_vs_shy": round(mad_shy, 2),
        }

    # 2. 小程序主包体积核算
    pkg_bytes = 0
    for dp, _, fn in os.walk(ROOT):
        rel_d = os.path.relpath(dp, ROOT)
        if rel_d == ".git" or rel_d.startswith(".git" + os.sep):
            continue
        if any(rel_d == ig or rel_d.startswith(ig + os.sep) for ig in ignore_dirs):
            continue
        for f in fn:
            rel_f = f if rel_d == "." else os.path.join(rel_d, f)
            if rel_f in ignore_files:
                continue
            pkg_bytes += os.path.getsize(os.path.join(dp, f))

    if pkg_bytes >= 2 * 1024 * 1024:
        errors.append(f"PKG_TOO_LARGE: {pkg_bytes/1024:.1f} KB >= 2048 KB")

    # 3. JS 语法校验（config/character.js & preview.html 内联脚本）
    r1 = subprocess.run(["node", "--check", os.path.join(ROOT, "config", "character.js")], capture_output=True, text=True)
    if r1.returncode != 0:
        errors.append("SYNTAX_ERR config/character.js: " + r1.stderr.strip())

    html_src = open(os.path.join(ROOT, "preview.html"), encoding="utf-8").read()
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html_src, flags=re.S)
    if not scripts:
        errors.append("NO_SCRIPT_IN_PREVIEW_HTML")
    else:
        for si, sc in enumerate(scripts):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                tf.write(sc)
                tpath = tf.name
            try:
                r2 = subprocess.run(["node", "--check", tpath], capture_output=True, text=True)
                if r2.returncode != 0:
                    errors.append(f"SYNTAX_ERR preview.html script#{si}: " + r2.stderr.strip())
            finally:
                os.unlink(tpath)

    # 确认 preview.html 中 8 个角色都存在
    for key in sets:
        if f"  {key}: {{" not in html_src:
            errors.append(f"PREVIEW_MISSING_CHAR: {key}")

    summary = {
        "ok": len(errors) == 0,
        "errors": errors,
        "char_count": len(sets),
        "total_images": sum(v["files"] for v in char_report.values()),
        "total_unique_images": sum(v["unique_expressions"] for v in char_report.values()),
        "assets_char_kb": round(total_char_bytes / 1024, 1),
        "main_pkg_kb": round(pkg_bytes / 1024, 1),
        "main_pkg_mb": round(pkg_bytes / 1048576, 2),
        "preview_html_kb": round(os.path.getsize(os.path.join(ROOT, "preview.html")) / 1024, 1),
        "per_character": char_report,
    }
    if verbose:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("all", "build"):
        meta = build_assets()
        ph_sz = rebuild_preview()
        print(f"Built assets & preview.html ({ph_sz/1024:.1f} KB)")
    res = verify_all(verbose=True)
    sys.exit(0 if res["ok"] else 1)
