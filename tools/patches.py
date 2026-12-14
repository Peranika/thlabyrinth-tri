"""ReadMe_{JP,EN}.txt の更新履歴を解析し、パッチノート JSON を作る。

本文中のスペル・スキル・装備・アイテム・敵の名前は、抽出済みデータと照合してリンク用の
セグメントに分割する。出力形式:
    [{ver, date, demo, ja: [block], en: [block]}]   (新しい順)
    block = {t: "item", tag, text: [seg], notes: [[seg]]} | {t: "para", lines: [[seg]], foot}
    seg   = "文字列" | {s: 表示文字列, k: 種別, id, c?: キャラID}
種別: sp スペル / sk スキル (c はキャラID) / ls 習得スペル / tr 鍛練スキル / ca 共通行動 /
      eq サブ装備 / it アイテム / en 敵 / es 敵スペル (e は使用する敵ID) / bf バフ / ?: 曖昧 (検索ページへ)
"""
from __future__ import annotations

import os
import re

HEAD_RE = re.compile(r"^■\s*(\d{1,4})/(\d{1,2})/(\d{2,4})\s*(.*)$")
VER_RE = re.compile(r"(体験版|Demo\s*)?ver\s*([\d.]+[a-z]?)", re.I)
TAG_RE = re.compile(r"^■?\s*\[([^\]]{1,20})\]\s*(.*)$")
INDENT = (" ", "\t", "　", "＞", ">")


def _date(a: str, b: str, c: str) -> str:
    y, m, d = (a, b, c) if len(a) == 4 else (c, a, b)  # EN の MM/DD/YYYY 混在を吸収
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def _section(path: str) -> list[str]:
    text = open(path, encoding="utf-8-sig").read().replace("\r\n", "\n")
    m = re.search(r"^\*\*\*\s*(更新履歴|Update History).*$", text, re.M)
    if not m:
        return []
    body = text[m.end():]
    end = body.find("DX Library")
    return (body[:end] if end >= 0 else body).split("\n")


def parse_readme(path: str) -> list[dict]:
    """更新履歴を版ごとに分割し、項目 (item) と段落 (para) のブロック列にする。"""
    out: list[dict] = []
    cur = None
    gap = True
    for raw in _section(path):
        line = raw.rstrip()
        hm = HEAD_RE.match(line.strip())
        if hm:
            vm = VER_RE.search(hm.group(4))
            cur = {"date": _date(*hm.group(1, 2, 3)), "ver": vm.group(2) if vm else "",
                   "demo": bool(vm and vm.group(1)), "blocks": []}
            out.append(cur)
            gap = True
            continue
        if cur is None:
            continue
        s = line.strip()
        if not s:
            gap = True
            continue
        if not cur["ver"]:  # 「■2025/04/10」の次行「体験版ver0104を公開。」
            vm = VER_RE.search(s)
            if vm:
                cur["ver"], cur["demo"] = vm.group(2), bool(vm.group(1))
                continue
        blocks = cur["blocks"]
        prev = blocks[-1] if blocks else None
        tm = TAG_RE.match(s)
        if tm:
            blocks.append({"t": "item", "tag": tm.group(1).strip(), "text": tm.group(2).strip(), "notes": []})
        elif s.startswith("※"):
            blocks.append({"t": "para", "lines": [s], "foot": True})
        elif prev and prev["t"] == "item" and (not gap or line.startswith(INDENT)):
            prev["notes"].append(s.lstrip("＞> 　\t"))
        elif prev and prev["t"] == "para" and not gap and not prev.get("foot"):
            prev["lines"].append(s)
        else:
            blocks.append({"t": "para", "lines": [s], "foot": False})
        gap = False
    return out


# ---------------------------------------------------------------- 名前リンク
_NORM = str.maketrans({**{chr(0xFF10 + i): str(i) for i in range(10)}, "　": " ", "ヤ": "ア"})


def _norm(s: str) -> str:
    """照合用の正規化 (文字数を変えない): 全角数字、全角空白、ダイア/ダイヤ。"""
    return s.translate(_NORM)


class Linker:
    KIND_RANK = {"sp": 0, "sk": 0, "ls": 1, "tr": 2, "ca": 3, "eq": 4, "it": 5, "en": 6, "es": 7}

    def __init__(self, data: dict, lang: str):
        self.lang = lang
        self.min_len = 3 if lang == "ja" else 5
        self.keys: dict[str, list] = {}
        self.buffs = {b["name"][lang]: b["id"] for b in data["buffs"] if b["name"].get(lang)}
        self.boss_lv: dict[int, list[int]] = {}
        for c in data["characters"]:
            for s in c["spells"]:
                if not s.get("shared"):
                    self._add(s["name"], "sp", s["id"], c["id"])
            for s in c["skills"]:
                if not s.get("shared"):
                    self._add(s["name"], "sk", s["id"], c["id"])
        for s in data["learnables"]:
            self._add(s["name"], "ls", s["id"])
        for s in data["training"]["skills"]:
            self._add(s["name"], "tr", s["id"])
        for s in data["commonActions"]:
            self._add(s["name"], "ca", s["id"])
        # 敵スペルは名前が一般的な語になりやすいので、日本語の「」付き表記のみ照合 (リンク先は使用する敵)
        user = {}
        for e in data["enemies"]:
            for sid in e.get("spellIds", []):
                user.setdefault(sid, e["id"])
        if lang == "ja":
            for s in data["enemySpells"]:
                if s["id"] in user:
                    self._add(s["name"], "es", s["id"], enemy=user[s["id"]], quoted_only=True)
        for q in data["equips"]["sub"]:
            self._add(q["name"], "eq", q["id"])
        for iid, it in data["items"].items():
            if it["kind"] != "サブ装備":
                self._add(it["name"], "it", int(iid))
        for e in data["enemies"]:
            if e["id"] >= 9990:
                continue
            self._add(e["name"], "en", e["id"])
            if e.get("boss") and e.get("lv"):
                self.boss_lv.setdefault(e["lv"], []).append(e["id"])  # 同Lvが複数なら最小ID (本体) を採る
        ks = sorted(self.keys, key=len, reverse=True)
        body = "|".join(map(re.escape, ks))
        self.re = re.compile(f"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])" if lang == "en" else f"(?:{body})")
        self.lv_re = re.compile(r"Lv\s?(\d+)\s?(?:ボス|[Bb]oss)")

    def _add(self, name: dict, kind: str, id_: int, char: int | None = None, enemy: int | None = None, quoted_only=False):
        n = (name.get(self.lang) or "").strip()
        if not n:
            return
        # 正式名 (tier 0) > スペル名の「」内 (tier 1) > スキル名に含まれる参照スペル名 (tier 2)
        # 例: スキル「マスタースパーク」:八卦炉強制冷却機構 の「マスタースパーク」は スペル 恋符「マスタースパーク」を指す
        forms = {n: 0}
        part = 2 if kind in ("sk", "tr") else 1
        if self.lang == "ja":
            forms.setdefault(n.replace("「", "").replace("」", ""), 0)
            for m in re.finditer(r"「(.{2,}?)」", n):  # 恋符「マスタースパーク」→ マスタースパーク
                for f in (m.group(0), m.group(1)):
                    forms.setdefault(f, part)
        else:
            for m in re.finditer(r'"(.{3,}?)"', n):  # Love Sign "Master Spark" → Master Spark
                forms.setdefault(m.group(1), part)
            m = re.match(r"(.{5,}?): ", n)  # Master Spark: Forced Hakkero ... → Master Spark
            if m and kind in ("sk", "tr"):
                forms.setdefault(m.group(1), part)
        for f, tier in forms.items():
            f = _norm(f.strip())
            if quoted_only and not (f.startswith("「") and f.endswith("」")):
                f = f"「{f}」" if "「" not in f else ""
            if not f:
                continue
            if len(f) < self.min_len and not (self.lang == "ja" and f.startswith("「")):
                continue
            lst = self.keys.setdefault(f, [])
            ent = {"k": kind, "id": id_, **({"c": char} if char else {}), **({"e": enemy} if enemy else {})}
            if all(e != ent for _, e in lst):
                lst.append((tier, ent))

    def _pick(self, key: str) -> dict:
        cands = [((t, self.KIND_RANK[c["k"]]), c) for t, c in self.keys[key]]
        best = min(r for r, _ in cands)
        top = [c for r, c in cands if r == best]
        return dict(top[0]) if len(top) == 1 else {"k": "?"}

    def segs(self, text: str) -> list:
        out: list = []

        def push(x):
            if isinstance(x, str) and out and isinstance(out[-1], str):
                out[-1] += x
            elif x:
                out.append(x)

        # [バフ名] は名前照合の対象外にして、バフとしてリンク
        for part in re.split(r"(\[[^\[\]]+\])", text):
            if part.startswith("[") and part.endswith("]"):
                bid = self.buffs.get(part[1:-1]) or self.buffs.get(re.sub(r"[\d.%％/].*$", "", part[1:-1]))
                push({"s": part, "k": "bf", "id": bid} if bid else part)
                continue
            norm, pos = _norm(part), 0
            hits = [(m.start(), m.end(), self._pick(m.group(0))) for m in self.re.finditer(norm)]
            for m in self.lv_re.finditer(part):
                ids = self.boss_lv.get(int(m.group(1)), [])
                if ids and not any(a < m.end() and m.start() < b for a, b, _ in hits):
                    hits.append((m.start(), m.end(), {"k": "en", "id": min(ids)}))
            for a, b, ent in sorted(hits, key=lambda x: x[0]):
                push(part[pos:a])
                push({"s": part[a:b], **ent})
                pos = b
            push(part[pos:])
        return out


def _ver_key(p: dict) -> str:
    return ("demo" if p["demo"] else "") + p["ver"]


def build_patches(root: str, data: dict) -> list[dict]:
    paths = {"ja": os.path.join(root, "ReadMe_JP.txt"), "en": os.path.join(root, "ReadMe_EN.txt")}
    if not all(os.path.exists(p) for p in paths.values()):
        print("ReadMe が見つからないためパッチノートをスキップ")
        return []
    res: dict[str, dict] = {}
    order: list[str] = []
    for lang, path in paths.items():
        lk = Linker(data, lang)
        for p in parse_readme(path):
            key = _ver_key(p)
            if key not in res:
                res[key] = {"ver": p["ver"], "date": p["date"], "demo": p["demo"], "ja": [], "en": []}
                order.append(key)
            for b in p["blocks"]:
                if b["t"] == "item":
                    b["text"] = lk.segs(b["text"])
                    b["notes"] = [lk.segs(n) for n in b["notes"]]
                else:
                    b["lines"] = [lk.segs(n) for n in b["lines"]]
            res[key][lang] = p["blocks"]
    return sorted((res[k] for k in order), key=lambda p: (p["date"], not p["demo"], p["ver"]), reverse=True)
