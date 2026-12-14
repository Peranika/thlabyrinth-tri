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
LOGO_EAST_BOX = (0, 75, 355, 395)  # 左払いの先の渦と葉の意匠まで含む
LOGO_EAST_SEED = (200, 300)
LOGO_OUTLINE = 7  # 縁取りの最大幅 (px)
LOGO_RING = 3  # 格子の隙間の縁として残す幅 (px)
LOGO_BAND = 4  # 縁取りを補修する幅 (塗りからの距離 px)
LOGO_OUTLINE_COLOR = (70, 0, 73, 255)  # ロゴの縁取りの色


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
    """ロゴの「東」だけを切り抜く (背景の渦・光・田の格子の隙間は透明にする)。

    背景の渦と文字は重なっているため矩形や輪郭線の塗りつぶしでは切れない。色で次の 3 種を見分ける:
      塗り   不透明で 青 ≧ 赤 + 5 (青紫〜ラベンダー。内側のピンクのハイライトも含む) か、白〜灰色 (渦の意匠)
      縁取り 不透明でほぼ緑成分のない暗紫 (70, 0, 73) 付近
      背景   ピンクの光 (赤 > 青) や半透明の画素
    塗りの 1 点から繋がる塗りを核とし、そこから LOGO_OUTLINE px 以内の縁取りを足す。
    塗りに囲まれた領域 (田の格子の隙間など) は、塗りから LOGO_RING px を縁として残し内側を透明にする。
    """
    im = Image.open(io.BytesIO(data)).convert("RGBA").crop(LOGO_EAST_BOX)
    w, h = im.size
    px = im.load()

    def fill(x, y):
        r, g, b, a = px[x, y]
        # 青紫〜ラベンダーの塗り、または渦・葉の意匠の白〜灰色 (無彩色)
        return a >= 250 and (b - r >= 5 or (abs(r - g) <= 12 and abs(b - r) <= 12 and g >= 50))

    def outline(x, y):
        r, g, b, a = px[x, y]
        return a >= 253 and g <= 40 and (r * 299 + g * 587 + b * 114) / 1000 < 110

    seed = (LOGO_EAST_SEED[0] - LOGO_EAST_BOX[0], LOGO_EAST_SEED[1] - LOGO_EAST_BOX[1])
    core = _flood(w, h, [seed], fill)
    allowed = Image.new("L", (w, h), 0)
    # 塗りの外へは縁取り色の画素だけを辿る (塗りと同系色の光を取り込まないため)
    allowed.putdata([255 if outline(x, y) else 0 for y in range(h) for x in range(w)])
    allowed = ImageChops.lighter(allowed, core)
    mask = core
    for _ in range(LOGO_OUTLINE):  # 塗りから届く範囲だけ縁取りを広げる (測地的膨張)
        mask = ImageChops.multiply(mask.filter(ImageFilter.MaxFilter(3)), allowed)
    cp = core.load()
    edge = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    outside = _flood(w, h, edge, lambda x, y: not cp[x, y])
    hole = ImageChops.invert(ImageChops.lighter(core, outside))
    hole_core = hole.filter(ImageFilter.MinFilter(LOGO_RING * 2 + 1))
    # 縁取りの補修: 塗りの周囲 LOGO_BAND px は必ず縁取りにする。元画像で縁取りが光と混ざって
    # 拾えなかった画素 (塗りでも縁取りでもないもの) は縁取り色で塗る
    band = ImageChops.subtract(core.filter(ImageFilter.MaxFilter(LOGO_BAND * 2 + 1)), core)
    bp, ap = band.load(), allowed.load()
    for y in range(h):
        for x in range(w):
            if bp[x, y] and not ap[x, y]:
                px[x, y] = LOGO_OUTLINE_COLOR
    mask = ImageChops.lighter(mask, band)
    mask = ImageChops.subtract(ImageChops.lighter(mask, hole), hole_core)
    mp = mask.load()
    mask = _flood(w, h, [seed], lambda x, y: mp[x, y] > 0)  # 離れた小片を除く
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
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
