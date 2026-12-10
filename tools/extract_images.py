"""立ち絵・敵画像を DXA アーカイブから取り出し、縮小 WebP で docs/img/ に保存する。

使い方:
    python tools/extract_images.py ["<ゲームのインストールフォルダ>"]

出力:
    docs/img/chara/NNN.webp       プレイヤーキャラ立ち絵 (StandL)
    docs/img/chara/NNN_s.webp     バストアップ (StandS)
    docs/img/enemy/NNNNN.webp     敵グラフィック
    docs/img/icon/*.png           能力・属性・状態異常アイコン (Party/ElemIcon.png を分割)
    (--icons を付けるとアイコンだけ出力)
画像の著作権はゲームの権利者にあります。公開する場合は権利者のガイドラインを確認すること。
必要: Pillow
"""
from __future__ import annotations

import io
import os
import re
import sys

from PIL import Image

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
