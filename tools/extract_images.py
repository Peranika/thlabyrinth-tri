"""立ち絵・敵画像を DXA アーカイブから取り出し、縮小 WebP で docs/img/ に保存する。

使い方:
    python tools/extract_images.py ["<ゲームのインストールフォルダ>"]

出力:
    docs/img/chara/NNN.webp       プレイヤーキャラ立ち絵 (StandL)
    docs/img/chara/NNN_s.webp     バストアップ (StandS)
    docs/img/enemy/NNNNN.webp     敵グラフィック
    docs/img/icon/*.png           能力・属性・状態異常アイコン (Party/ElemIcon.png を分割)
    docs/favicon.ico, favicon.png タイトルロゴ (Title/00.png) の「東」を切り抜いたファビコン
    (--icons を付けるとアイコンとファビコンだけ出力)
画像の著作権はゲームの権利者にあります。公開する場合は権利者のガイドラインを確認すること。
必要: Pillow
"""
from __future__ import annotations

import io
import os
import re
import sys
from collections import deque

from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dxa import DXArchive  # noqa: E402

DEFAULT_GAME = r"D:\SteamLibrary\steamapps\common\Labyrinth of Touhou Tri"
PASSWORD = b"RanceXisBestGameEver"  # 実行時に DxLib の鍵生成関数へ渡される文字列
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "img")

RULES = [  # (正規表現, 出力パス, 最大辺)
    (r"Chara/StandL_(\d{3})\.png", "chara/{0}.webp", 720),
    (r"Chara/StandS_(\d{3})\.png", "chara/{0}_s.webp", 360),
    (r"Enemy/(\d{5})\.png", "enemy/{0}.webp", 640),
]

# Party/ElemIcon.png: 48px 四方のアイコンが Party.tsv の能力名と同じ順で 28 個並ぶ
ICON_SHEET = "Party/ElemIcon.png"
ICON_NAMES = ["hp", "mp", "tp", "atk", "def", "mag", "mnd", "spd", "acc", "eva",
              "fire", "ice", "wind", "nature", "magic", "spirit", "dark", "phys", "none",
              "poison", "paralyze", "heavy", "shock", "terror", "silence", "death", "debuff", "buff"]


def save_icons(data: bytes):
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    os.makedirs(os.path.join(OUT, "icon"), exist_ok=True)
    for i, name in enumerate(ICON_NAMES):
        im.crop((i * 48, 0, i * 48 + 48, 48)).save(os.path.join(OUT, "icon", name + ".png"), optimize=True)


# タイトルロゴ: 「東」の範囲と、その塗り (青紫の文字本体) の中の 1 点 (ロゴ画像上の座標)
LOGO = "Title/00.png"
LOGO_EAST_BOX = (95, 75, 355, 395)
LOGO_EAST_SEED = (200, 300)


def _flood(w: int, h: int, starts, ok) -> Image.Image:
    """starts から ok(x, y) を満たす画素を 4 近傍で塗りつぶしたマスクを返す。"""
    m = Image.new("L", (w, h), 0)
    mp = m.load()
    q = deque(starts)
    while q:
        x, y = q.popleft()
        if 0 <= x < w and 0 <= y < h and not mp[x, y] and ok(x, y):
            mp[x, y] = 255
            q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return m


def save_favicon(data: bytes):
    """ロゴの「東」だけを切り抜く。

    背景の渦 (マゼンタ) と文字は重なっているため矩形では切れない。文字の塗り (緑成分が高い青紫) と
    縁取り (暗色) を「文字らしい画素」とし、塗りの 1 点から繋がる領域を取る → 囲まれた穴を埋める →
    オープニングで細い渦の線を削る → 最大の連結部分だけ残す、の順でマスクを作る。
    """
    im = Image.open(io.BytesIO(data)).convert("RGBA").crop(LOGO_EAST_BOX)
    w, h = im.size
    px = im.load()

    def glyph(x, y):
        r, g, b, a = px[x, y]
        return a > 200 and (g >= 100 or (r * 299 + g * 587 + b * 114) / 1000 < 60)

    seed = (LOGO_EAST_SEED[0] - LOGO_EAST_BOX[0], LOGO_EAST_SEED[1] - LOGO_EAST_BOX[1])
    body = _flood(w, h, [seed], glyph).load()
    edge = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    outside = _flood(w, h, edge, lambda x, y: not body[x, y])
    mask = outside.point(lambda v: 0 if v else 255).filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7))
    mp = mask.load()
    mask = _flood(w, h, [seed], lambda x, y: mp[x, y] > 0)
    mask = mask.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    im.putalpha(ImageChops.multiply(mask, im.getchannel("A")))
    im = im.crop(im.getbbox())
    side = max(im.size)
    sq = Image.new("RGBA", (side, side))
    sq.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
    docs = os.path.join(OUT, "..")
    sq.resize((192, 192), Image.LANCZOS).save(os.path.join(docs, "favicon.png"), optimize=True)
    sq.save(os.path.join(docs, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])


def save(data: bytes, path: str, maxside: int):
    im = Image.open(io.BytesIO(data))
    im.thumbnail((maxside, maxside), Image.LANCZOS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, "WEBP", quality=82, method=6)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    icons_only = "--icons" in sys.argv
    root = args[0] if args else DEFAULT_GAME
    files = {}
    for name in ("img1.dxa", "img2.dxa"):  # img2 は更新パッチ: 後勝ち
        a = DXArchive(os.path.join(root, "Content", name), PASSWORD)
        for e in a.entries:
            files[e["path"]] = (a, e)
    a, e = files[ICON_SHEET]
    save_icons(a.read(e))
    a, e = files[LOGO]
    save_favicon(a.read(e))
    if icons_only:
        return
    n = 0
    for path, (a, e) in sorted(files.items()):
        for pat, out, side in RULES:
            m = re.fullmatch(pat, path)
            if m:
                save(a.read(e), os.path.join(OUT, out.format(m.group(1))), side)
                n += 1
    print("saved", n)


if __name__ == "__main__":
    main()
