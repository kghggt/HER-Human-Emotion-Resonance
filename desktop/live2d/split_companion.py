"""把正面参考图拆成 Live2D 用的透明图层，并写成 PSD。"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from psd_tools import PSDImage

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(
    os.path.dirname(ROOT),
    "..",
    "..",
    ".cursor",
    "projects",
    "d-My-project-AI-assistant",
    "assets",
    "live2d_front_master.png",
)
# 上面的相对路径不可靠，调用时传入绝对路径
OUT = os.path.join(ROOT, "companion")


def classify(rgb: np.ndarray) -> np.ndarray:
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = mx - mn
    label = np.zeros(r.shape, np.uint8)  # 0 背景
    bg = (sat < 18) & (r > 175) & (r < 230) & (np.abs(r - g) < 16) & (np.abs(g - b) < 16)
    cloth = (~bg) & (sat < 28) & (r > 225) & (g > 220) & (b > 205)
    hair = (~bg) & (~cloth) & (r > 120) & (r > g + 12) & (r > b + 18) & (g < 210)
    eye = (~bg) & (~hair) & (b > r + 8) & (b > 90) & (g > 70)
    dark = (~bg) & (mx < 90)
    skin = (~bg) & (~cloth) & (~hair) & (~eye) & (~dark) & (r > 160) & (g > 120) & (r > b)
    label[cloth] = 3
    label[hair] = 1
    label[eye] = 5
    label[dark] = 4
    label[skin] = 2
    # 剩下的前景并进最近的大类：偏白算衣服，偏粉算头发，其余算皮肤
    rest = (~bg) & (label == 0)
    label[rest & (sat < 35) & (r > 200)] = 3
    label[rest & (r > g + 8)] = 1
    label[rest & (label == 0)] = 2
    return label


def mask_to_rgba(rgb: np.ndarray, mask: np.ndarray) -> Image.Image:
    rgba = np.zeros((*rgb.shape[:2], 4), np.uint8)
    rgba[:, :, :3] = rgb
    rgba[:, :, 3] = mask.astype(np.uint8) * 255
    img = Image.fromarray(rgba, "RGBA")
    # 收一点边缘锯齿
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(0.4))
    img.putalpha(alpha)
    return img


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    img = Image.fromarray((mask.astype(np.uint8) * 255), "L")
    img = img.filter(ImageFilter.MaxFilter(radius * 2 + 1))
    return np.array(img) > 0


def largest_blob(mask: np.ndarray) -> np.ndarray:
    """只留最大连通域，去掉碎点。"""
    from PIL import ImageDraw as _D  # noqa: F401

    img = Image.fromarray((mask.astype(np.uint8) * 255), "L")
    # 用 scipy 没有就用粗略的开运算
    img = img.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    return np.array(img) > 0


def fill_skin(rgb: np.ndarray, skin: np.ndarray, region: np.ndarray) -> np.ndarray:
    """在 region 里用脸颊平均色铺一层皮肤，供头发底下使用。"""
    cheek = skin.copy()
    h, w = skin.shape
    cheek[: int(h * 0.32), :] = False
    cheek[int(h * 0.5) :, :] = False
    if cheek.any():
        color = rgb[cheek].mean(axis=0)
    else:
        color = np.array([254, 220, 200], np.float32)
    out = np.zeros((*rgb.shape[:2], 4), np.uint8)
    out[region, 0] = np.clip(color[0], 0, 255)
    out[region, 1] = np.clip(color[1], 0, 255)
    out[region, 2] = np.clip(color[2], 0, 255)
    out[region, 3] = 255
    return out


def main(src: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        if name.startswith("_") or name.endswith(".png"):
            os.remove(os.path.join(OUT, name))
    rgb_img = Image.open(src).convert("RGB")
    rgb = np.array(rgb_img)
    h, w = rgb.shape[:2]
    label = classify(rgb)

    hair = label == 1
    skin = label == 2
    cloth = label == 3
    dark = label == 4
    eye = label == 5
    fg = label != 0

    # 领口：从画面中部往下，第一次出现成片衣服的那一行
    row_counts = cloth.sum(axis=1)
    start = int(h * 0.36)
    wide = np.where(row_counts[start:] > 80)[0]
    collar = int(start + wide[0]) if len(wide) else int(h * 0.48)
    yy = np.arange(h)[:, None]
    xx = np.arange(w)[None, :]
    neck = (yy > collar - int(h * 0.045)) & (yy < collar + 6) & (np.abs(xx - (w // 2)) < int(w * 0.1))
    hair[neck] = False
    skin[neck & fg & ~cloth] = True
    # 只收拾领口以下被误分成头发的碎点
    stray = hair & (yy > collar)
    hair[stray] = False
    cloth[stray & (rgb[:, :, 0] > 220) & (rgb[:, :, 1] > 210)] = True
    skin[stray & ~cloth & fg] = True

    # 眼睛只留头部那一排，丢掉衣服和头发上的零星蓝点
    head_eye = eye & (yy < collar) & (yy > int(h * 0.18))
    eys, exs = np.where(head_eye)
    if len(exs) == 0:
        raise SystemExit("没有找到眼睛")
    eye_mid = int(np.median(eys))
    eye = head_eye & (np.abs(yy - eye_mid) < 36)
    ys, xs = np.where(eye)
    eye_box = np.zeros_like(eye)
    pad = 18
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + pad)
    y0, y1 = max(0, ys.min() - pad), min(h, ys.max() + pad + 8)
    eye_box[y0:y1, x0:x1] = True
    # 左右眼分开，避免把鼻梁算进去：只保留离蓝色像素较近的点
    near_eye = dilate(eye, 10)
    sclera = eye_box & near_eye & (label != 1) & ((label == 2) | (label == 4) | (label == 5) | (label == 0))
    # 眼白：眼睛附近偏亮、不是头发
    bright = (rgb[:, :, 0] > 200) & (rgb[:, :, 1] > 190) & (rgb[:, :, 2] > 180)
    sclera = near_eye & bright & (label != 1) & (label != 3)
    iris = eye | (near_eye & dark)
    lash = near_eye & dark & (np.arange(h)[:, None] < (ys.mean()))
    # 睫毛带：眼睛上沿的深色
    lash = dilate(eye, 6) & dark

    # 嘴：脸部下半中线附近的深色或偏红像素
    face_ys, face_xs = np.where((skin & (np.arange(h)[:, None] < collar)) | eye)
    cx = int(np.median(face_xs))
    cy = int(np.median(face_ys))
    mouth_band = np.zeros((h, w), bool)
    my0 = min(collar - 8, cy + int(h * 0.045))
    my1 = min(collar - 2, my0 + int(h * 0.035))
    mx0, mx1 = cx - int(w * 0.045), cx + int(w * 0.045)
    mouth_band[my0:my1, mx0:mx1] = True
    lips = mouth_band & (dark | ((rgb[:, :, 0] < 230) & (rgb[:, :, 0] > rgb[:, :, 1] + 8) & (np.arange(h)[:, None] > cy)))

    # 头发拆成后发、刘海、呆毛
    hair_front = hair
    hair_back = np.zeros_like(hair)

    # 脸底：皮肤，并在刘海底下铺一圈
    under = dilate(skin, 6) & hair & fg
    face_plate = fill_skin(rgb, skin, under | skin)
    # 用真实皮肤像素盖掉平均色，边缘才自然
    face_rgba = face_plate.copy()
    face_rgba[skin, :3] = rgb[skin]
    face_rgba[skin, 3] = 255

    # 脖子留在脸上，衣服从领口开始。手臂皮肤算在身体上。
    arm = skin & (np.arange(h)[:, None] > collar - int(h * 0.02)) & (
        np.abs(np.arange(w)[None, :] - cx) > int(w * 0.16)
    )
    body_mask = (cloth | arm) & (np.arange(h)[:, None] > collar - 8)

    # 脸上去掉已经被分到眼睛、嘴、手臂的部分
    face_rgba[collar + 22 :, :, 3] = 0
    face_keep = skin & ~arm & ~sclera & ~iris
    face_keep[collar + 22 :, :] = False
    face_rgba[face_keep, :3] = rgb[face_keep]
    face_rgba[face_keep, 3] = 255
    # 清掉手臂处误铺的脸
    face_rgba[arm, 3] = 0

    layers = {
        "hair_back": mask_to_rgba(rgb, hair_back),
        "body": mask_to_rgba(rgb, body_mask),
        "face": Image.fromarray(face_rgba, "RGBA"),
        "eye_white": mask_to_rgba(rgb, sclera & ~iris),
        "iris": mask_to_rgba(rgb, iris),
        "lash": mask_to_rgba(rgb, lash),
        "mouth": mask_to_rgba(rgb, lips),
        "hair_front": mask_to_rgba(rgb, hair_front),
    }

    # 口腔：画在嘴唇后面，比嘴唇略大
    mouth_inside = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if lips.any():
        ly, lx = np.where(lips)
        draw = ImageDraw.Draw(mouth_inside)
        box = [int(lx.min()) + 2, int(ly.mean()) - 2, int(lx.max()) - 2, int(ly.max()) + 4]
        draw.ellipse(box, fill=(196, 96, 104, 255))
        # 上牙一条
        draw.rectangle(
            [box[0] + 8, box[1] + 2, box[2] - 8, box[1] + 7],
            fill=(255, 248, 245, 255),
        )
    ordered = {
        "body": layers["body"],
        "mouth_inside": mouth_inside,
        "face": layers["face"],
        "eye_white": layers["eye_white"],
        "iris": layers["iris"],
        "lash": layers["lash"],
        "mouth": layers["mouth"],
        "hair_front": layers["hair_front"],
    }
    layers = {name: img for name, img in ordered.items() if img.getchannel("A").getbbox()}

    for name, img in layers.items():
        img.save(os.path.join(OUT, f"{name}.png"))

    preview = Image.new("RGBA", (w, h), (208, 208, 208, 255))
    for img in layers.values():
        preview.alpha_composite(img)
    preview.convert("RGB").save(os.path.join(OUT, "_preview.png"))

    def _skip_preview(self):
        return None

    PSDImage._update_preview = _skip_preview
    psd = PSDImage.new("RGBA", (w, h), color=(0, 0, 0, 0))
    for name, img in layers.items():
        psd.create_pixel_layer(img, name=name)
    psd.save(os.path.join(OUT, "companion.psd"))
    print("saved", OUT, "layers", list(layers))


if __name__ == "__main__":
    import sys

    main(sys.argv[1])
