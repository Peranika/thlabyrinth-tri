"""東方の迷宮tri (Labyrinth of Touhou Tri) のゲームデータを解析し、サイト用 JSON を出力する。

使い方:
    python tools/extract.py ["<ゲームのインストールフォルダ>"]

出力: docs/data/*.json

データの所在 (Content/ 以下):
  txt1/{JP,EN}/*.tsv  UTF-16LE の表。行番号 (1 始まり) がそのまま ID。
  data1/SkillTree/NN_M.csv  キャラ NN の固有スキルツリー
  data1/SkillTree/00_T.csv  鍛練スキルツリー
ReadMe_{JP,EN}.txt の更新履歴はパッチノートとして tools/patches.py で解析する。
敵のステータス値・スペルのバフ効果量などは実行ファイル内にハードコードされており、ここでは扱わない。
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys

DEFAULT_GAME = r"D:\SteamLibrary\steamapps\common\Labyrinth of Touhou Tri"
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "data")
LANGS = ("JP", "EN")


# ---------------------------------------------------------------- 読み込み
def read_text(path: str) -> str:
    b = open(path, "rb").read()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16")
    for enc in ("utf-8-sig", "cp932"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", errors="replace")


class Table:
    """行番号 = ID の TSV。rows[id] = 列のリスト。"""

    def __init__(self, path: str):
        lines = read_text(path).split("\r\n")
        if len(lines) == 1:
            lines = lines[0].split("\n")
        self.rows = [None] + [ln.split("\t") for ln in lines]

    def get(self, i: int, col: int = 0, default: str = "") -> str:
        if 0 < i < len(self.rows) and col < len(self.rows[i]):
            return self.rows[i][col].strip()
        return default

    def __len__(self):
        return len(self.rows)


class Game:
    def __init__(self, root: str):
        self.root = root
        self.content = os.path.join(root, "Content")
        self.t = {lang: {} for lang in LANGS}

    def tbl(self, name: str, lang: str = "JP") -> Table:
        if name not in self.t[lang]:
            self.t[lang][name] = Table(os.path.join(self.content, "txt1", lang, name))
        return self.t[lang][name]

    def both(self, name: str, i: int, col: int = 0) -> dict:
        return {"ja": clean(self.tbl(name, "JP").get(i, col)), "en": clean(self.tbl(name, "EN").get(i, col))}


def clean(s: str) -> str:
    if s in ("n", "0") or re.fullmatch(r"(Name|Exp|Spell|CNum)\d+", s or ""):
        return ""
    return s.replace("@", "\n").strip()


# ---------------------------------------------------------------- 定義
ELEMENTS = {1: "炎", 2: "氷", 3: "風", 4: "然", 5: "魔", 6: "霊", 7: "冥", 8: "物", 9: "無"}
ELEMENTS_EN = {}  # Party.tsv から読む
POWER_STATS = ["攻撃", "魔力", "防御", "精神", "敏捷"]  # 威力(16桁) 3桁×5 の並び (3〜5番目は推定)
DEF_STATS = ["防御", "精神"]  # 防御(7桁) 3桁×2
SPELL_CAT = {1: "物攻", 2: "魔攻", 3: "補助", 4: "回復"}
RANGE_SIDE = {0: "敵", 1: "味方", 2: "自分", 3: "敵味方"}
RANGE_MOD = {1: "拡散", 2: "減衰"}  # 推定
ATTACK_NAMES = {"近接通常攻撃", "弾幕通常攻撃", "集中", "防御", "逃走"}
AILMENTS = ["猛毒", "麻痺", "鈍重", "衝撃", "恐怖", "沈黙", "即死"]
DEBUFFS = ["攻撃", "防御", "魔力", "精神", "敏捷", "命中", "回避"]  # 能力低下耐性の並び (推定)
RACES = ["人間", "妖怪", "幽霊", "樹木", "魔獣", "飛行", "妖蟲", "水棲", "無機", "鬼族", "龍族", "神霊", "夢幻", "他種"]
CATEGORIES = ["重厚", "武器", "魔術", "防具", "服飾", "伝説", "文明", "動物", "無機", "植物", "活力", "工学", "神秘", "属性", "狂気"]
EQUIP_STATS = (["HP", "MP", "TP", "攻撃", "防御", "魔力", "精神", "敏捷", "命中", "回避"]
               + [f"{e}耐性" for e in ["炎", "氷", "風", "然", "魔", "霊", "冥", "物", "無"]]
               + [f"{a}耐性" for a in AILMENTS] + ["低下耐性", "MP回復"])  # 最後の2つは推定


def load_exe_spell_effects(root: str) -> dict:
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import exe_spells
    except ImportError as e:
        print("exe 解析をスキップ:", e)
        return {}
    return exe_spells.extract(os.path.join(root, "THLabyrinth3.exe"))


def load_exe_enemies(root: str) -> dict:
    """exe から敵データを抽出 (pefile/capstone が無ければ空)。"""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import exe_enemies
    except ImportError as e:
        print("exe 解析をスキップ:", e)
        return {}
    return exe_enemies.extract(os.path.join(root, "THLabyrinth3.exe"))


def material(code: int) -> dict:
    """素材コード (アイテムID×100 + 個数) を分解する。"""
    return {"item": code // 100, "n": code % 100}


def build_items(g: "Game"):
    items, equips = {}, []
    se, se_en = g.tbl("SubEquip.tsv"), g.tbl("SubEquip.tsv", "EN")
    for i in range(1, 500):
        name = clean(se.get(i, 0))
        if not name or name.startswith("SEq") or len(se.rows[i] or []) < 57:
            continue
        r = se.rows[i]
        nm = {"ja": name, "en": clean(se_en.get(i, 0))}
        items[i] = {"kind": "サブ装備", "name": nm}
        stats = {EQUIP_STATS[k]: num(r[16 + k]) for k in range(28) if num(r[16 + k])}
        equips.append({
            "id": i, "name": nm,
            "cats": [CATEGORIES[k] for k in range(15) if num(r[1 + k])],
            "stats": stats,
            "rarity": ["", "ユニーク", "レジェンダリー"][num(r[44])] if num(r[44]) < 3 else str(r[44]),
            "growth": num(r[45]),
            "price": num(r[46]),
            # 列48〜51: 作成素材 (アイテムID×100 + 個数)。exe の表示処理は「%s × %d」で描画する。
            # アイテムIDは 1〜499 サブ装備 / 500+N 素材 なので、他のサブ装備を素材にするものもある。
            "materials": [material(num(r[k])) for k in range(48, 52) if num(r[k])],
            # 列55: 強化素材 (月光石系のアイテムID)。強化Lv 2 / 5 / 9 の強化時に ×1 / ×2 / ×3 必要。
            "enhance": num(r[55]) if num(r[55]) > 500 else 0,
            # 列52〜54: 強化Lv3/6/9 で加算される特殊効果 (SpecialEffect 行番号×1000 + 効果量)。
            # exe 内で 強化Lv>=3,6,9 のとき (code/1000, code%1000) を効果加算関数に渡している。
            "bonuses": [{"lv": 3 * (k - 51), "id": num(r[k]) // 1000,
                         "name": g.both("SpecialEffect.csv", num(r[k]) // 1000), "value": num(r[k]) % 1000}
                        for k in range(52, 55) if num(r[k])],
            "rank": num(r[55]) - 513 if num(r[55]) else 0,
            "desc": {"ja": clean(r[56]) if len(r) > 56 else "", "en": clean(se_en.get(i, 56))},
        })
    for name, base, kind, dcol in (("MaterialItem.tsv", 500, "素材", 3), ("SpecialItem.tsv", 800, "特殊", 1),
                                   ("MainSPItem.tsv", 1000, "覚醒アイテム", None), ("RestItem.tsv", 1200, "休憩", 8)):
        t = g.tbl(name)
        for i in range(1, min(len(t), 200 if base < 1000 else 300)):
            n = clean(t.get(i, 0))
            if n and not re.fullmatch(r"[\w-]*\d+", n):
                items[base + i] = {"kind": kind, "name": g.both(name, i),
                                   "desc": g.both(name, i, dcol) if dcol is not None else {"ja": "", "en": ""}}
    # メイン装備 (キャラ c の Rank k は行 10c+k)
    me = g.tbl("MainEquip.tsv")
    mains = []
    for c in range(1, 60):
        for k in range(1, 11):
            n = clean(me.get(10 * c + k, 0))
            if not n or re.fullmatch(r"\d+", n):
                continue
            mains.append({"char": c, "rank": k, "name": g.both("MainEquip.tsv", 10 * c + k),
                          "materials": [material(num(me.get(10 * c + k, j))) for j in range(1, 6) if num(me.get(10 * c + k, j))]})
    return {str(k): v for k, v in sorted(items.items())}, {"sub": equips, "main": mains}


def num(s: str) -> int:
    s = (s or "0").replace(",", "").strip()
    try:
        return int(s)
    except ValueError:
        try:
            return int(float(s))
        except ValueError:
            return 0


def parse_elements(code: int) -> list[str]:
    if code <= 0 or code >= 1000:
        return []
    return [ELEMENTS.get(int(d), d) for d in str(code) if d != "0"]


def parse_range(code: int, battle: Table) -> dict:
    side, shape, mod = code // 100, (code // 10) % 10, code % 10
    label = battle.get(200 + side * 10 + shape) or f"範囲{code}"
    if side == 3:
        label = battle.get(230)
    r = {"code": code, "label": label}
    if mod:
        r["mod"] = RANGE_MOD.get(mod, f"修飾{mod}")
    return r


def parse_power(raw: str) -> dict | None:
    v = (raw or "").replace(",", "")
    if not v.isdigit() or int(v) == 0:
        return None
    digits = v[-15:].rjust(15, "0")
    prefix = v[:-15] or "0"
    stats = {}
    for i, name in enumerate(POWER_STATS):
        n = int(digits[i * 3:i * 3 + 3])
        if n:
            stats[name] = n
    return {"kind": "heal" if prefix == "22" else "damage", "prefix": int(prefix), "stats": stats}


def parse_defense(raw: str) -> dict | None:
    v = (raw or "").replace(",", "")
    if not v.isdigit() or int(v) == 0:
        return None
    digits = v[-6:].rjust(6, "0")
    return {name: int(digits[i * 3:i * 3 + 3]) for i, name in enumerate(DEF_STATS) if int(digits[i * 3:i * 3 + 3])}


def spell_record(g: Game, sid: int) -> dict | None:
    sp = g.tbl("Spell.tsv")
    name = sp.get(sid, 0)
    if not clean(name) or re.fullmatch(r"-\d+", clean(name)):  # "-9" 等は空き枠のダミー
        return None
    battle = g.tbl("Battle.tsv")
    row = lambda c: sp.get(sid, c)
    sk = g.tbl("Skill.tsv")
    cat_code = num(sk.get(sid, 1))
    desc_ja = clean(sk.get(sid, 3))
    desc_en = clean(g.tbl("Skill.tsv", "EN").get(sid, 4))  # EN 版は 2 列目に空列が入る
    exp_ja, exp_en = clean(row(16)), clean(g.tbl("Spell.tsv", "EN").get(sid, 16))
    if exp_ja:  # 敵スペルは Spell.tsv 側に説明文を持つ
        desc_ja, desc_en = exp_ja, exp_en or desc_en
    rec = {
        "id": sid,
        "name": {"ja": clean(name), "en": clean(g.tbl("Spell.tsv", "EN").get(sid, 0))},
        "mp": num(row(1)),
        "range": parse_range(num(row(2)), battle),
        "element": parse_elements(num(row(3))),
        "power": parse_power(row(4)),
        "defense": parse_defense(row(5)),
        "rate": num(row(6)),
        "hit": num(row(7)),
        "delay": num(row(8)),
        "ct": num(row(9)),
        "turnMultiple": num(row(10)),
        "turnMin": num(row(11)),
        "turnCost": num(row(12)),
        "tp": num(row(13)),
        "drate": [num(row(14)), num(row(15))],
        "desc": {"ja": desc_ja, "en": desc_en},
    }
    if sid < 2000 and cat_code:
        rec["cat"] = SPELL_CAT.get(cat_code // 10, str(cat_code))
        rec["cost"] = num(sk.get(sid, 2))
    return rec


def skill_record(g: Game, kid: int) -> dict | None:
    sk = g.tbl("Skill.tsv")
    name = clean(sk.get(kid, 0))
    if not name or name.startswith("-") or "↓" in name:
        return None
    if "---" in name or re.fullmatch(r"S\d+", name):  # "■09チルノ-----" 等の区切り行・"S2169" 等の未使用枠
        return None
    return {
        "id": kid,
        "name": {"ja": name, "en": clean(g.tbl("Skill.tsv", "EN").get(kid, 0))},
        "type": num(sk.get(kid, 1)),
        "cost": num(sk.get(kid, 2)),
        "desc": {"ja": clean(sk.get(kid, 3)), "en": clean(g.tbl("Skill.tsv", "EN").get(kid, 4))},
    }


# ---------------------------------------------------------------- スキルツリー
def parse_tree(path: str, sep: str) -> list[list[dict | None]]:
    """セル = "ID<sep>前提"。前提は 3 桁 (行[1始まり]+列2桁) の連結。
    00_T.csv は表計算ソフト経由で小数化されており ("7006.1" = 7006 / 100)、末尾ゼロを補う。"""
    grid = []
    for line in read_text(path).splitlines():
        if not line.strip():
            continue
        row = []
        for cell in line.split(","):
            cell = cell.strip()
            if sep in cell:
                a, b = cell.split(sep, 1)
            else:
                a, b = cell, ""
            cid = num(a)
            if not cid:
                row.append(None)
                continue
            if b and b != "0":
                if sep == "." and len(b) % 3:
                    b = b + "0" * (3 - len(b) % 3)
                # 行は 1 始まり → 0 始まりへ
                refs = [[int(b[i]) - 1, int(b[i + 1:i + 3])] for i in range(0, len(b), 3)]
            else:
                refs = []
            row.append({"id": cid, "refs": refs})
        grid.append(row)
    return grid


def resolve_tree(grid, is_node) -> list[dict]:
    """ツリーをノード一覧に変換。接続用セル (is_node=False) は辿って実ノードの前提にまとめる。"""
    def cell(r, c):
        if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
            return grid[r][c]
        return None

    def real_refs(r, c, seen=None):
        seen = seen or set()
        out = []
        for rr, cc in (cell(r, c) or {}).get("refs", []):
            if (rr, cc) in seen:
                continue
            seen.add((rr, cc))
            t = cell(rr, cc)
            if not t:
                continue
            if is_node(t["id"]):
                out.append(t["id"])
            else:
                out += real_refs(rr, cc, seen)
        return out

    nodes = []
    for r, row in enumerate(grid):
        for c, x in enumerate(row):
            if x and is_node(x["id"]):
                nodes.append({"id": x["id"], "row": r, "col": c,
                              "req": list(dict.fromkeys(real_refs(r, c)))})
    return nodes


# ゲーム用語の英語表記: (表, 行) の JP/EN 対応から作る。サイトの英語表示で用語を置き換えるのに使う
TERM_ROWS = {
    "Party.tsv": [*range(10, 38), 46, 53, 61, *range(170, 184), *range(210, 225), 250, 251],
    "Battle.tsv": [94, 168, 172, 174, 176, 197, 198, *range(200, 204), *range(210, 214), *range(220, 223), 230, 231, 280],
}
TERM_EXTRA = {"物攻": "PHY Atk", "魔攻": "MYS Atk", "補助": "Support", "回復": "Heal", "素材": "Material",
              "休憩": "Break Item", "特殊": "Special Item", "覚醒アイテム": "Awakening Item", "サブ装備": "Sub Equipment", "MP回復": "MP Regen"}


def game_terms(g: Game) -> dict:
    terms = {}
    for name, rows in TERM_ROWS.items():
        ja, en = g.tbl(name), g.tbl(name, "EN")
        for i in rows:
            a, b = (ja.get(i) or "").strip(), (en.get(i) or "").strip()
            if a and b and a != b:
                terms.setdefault(a, b)
    terms.update(TERM_EXTRA)
    for k in list(ELEMENTS.values()) + AILMENTS + ["低下"]:  # 装備の「炎耐性」等
        terms[f"{k}耐性"] = f"{terms.get(k, k)} Res."
    return terms


# ---------------------------------------------------------------- 本体
def build(g: Game) -> dict:
    party = g.tbl("Party.tsv")
    global ELEMENTS_EN
    ELEMENTS_EN = {i: g.tbl("Party.tsv", "EN").get(19 + i) for i in ELEMENTS}
    out = {}

    # --- キャラクター
    tree_dir = os.path.join(g.content, "data1", "SkillTree")
    chars = []
    for cid in range(1, 100):
        nm = g.both("CharaName.tsv", 10 + cid)
        if not nm["ja"]:
            continue
        spells = [s for s in (spell_record(g, sid) for sid in range(cid * 20, cid * 20 + 20)) if s]
        skill_base = 2050 + cid * 50
        skills = [s for s in (skill_record(g, k) for k in range(skill_base, skill_base + 50)) if s]
        tree = []
        tp = os.path.join(tree_dir, f"{cid:02d}_M.csv")
        if os.path.exists(tp):
            tree = resolve_tree(parse_tree(tp, "/"), lambda i: True)
        # 他キャラと共通のスキル/スペルがツリーに載っている場合は shared として追加
        have = {s["id"] for s in spells} | {s["id"] for s in skills}
        for n in tree:
            if n["id"] in have:
                continue
            rec = spell_record(g, n["id"]) if n["id"] < 2000 else skill_record(g, n["id"])
            if rec:
                rec["shared"] = True
                (spells if n["id"] < 2000 else skills).append(rec)
                have.add(n["id"])
        chars.append({
            "id": cid,
            "name": nm,
            "fullName": g.both("FullName.tsv", 10 + cid),
            "className": g.both("ClassName.tsv", 10 + cid),
            "commentary": g.both("Commentary.tsv", 10 + cid),
            "spells": spells,
            "skills": skills,
            "tree": tree,
        })
    out["characters"] = chars

    # --- 習得スペル (Learn.tsv: 行 i → スペル 1299+i)
    learn = g.tbl("Learn.tsv")
    learn_en = g.tbl("Learn.tsv", "EN")
    learnables = []
    for i in range(2, len(learn)):
        sid = 1299 + i
        rec = spell_record(g, sid)
        if not rec:
            continue
        rec["condition"] = {"ja": clean(learn.get(i, 1)), "en": clean(learn_en.get(i, 1))}
        rec["learnRaw"] = [num(learn.get(i, c)) for c in range(2, 14)]
        learnables.append(rec)
    out["learnables"] = learnables

    # --- 鍛練ツリー
    training = [s for s in (skill_record(g, k) for k in range(7000, 7400)) if s]
    tgrid = parse_tree(os.path.join(tree_dir, "00_T.csv"), ".")
    out["training"] = {"skills": training, "tree": resolve_tree(tgrid, lambda i: i >= 1000)}

    # --- 共通行動
    out["commonActions"] = [s for s in (spell_record(g, i) for i in range(2, 20)) if s]

    # --- ボスが使い得るスペル (プレイヤー側スペルを流用するボスもいるため全スペルが候補)
    sp = g.tbl("Spell.tsv")
    enemy_spells = {}
    for sid in range(20, len(sp)):
        rec = spell_record(g, sid)
        if rec:
            enemy_spells[sid] = rec

    # --- アイテム (ドロップ ID 体系: 1-499 サブ装備 / 500+N 素材 / 800+N 特殊 / 1000+N 覚醒)
    out["items"], out["equips"] = build_items(g)

    # --- 敵 (テキスト: 名前・行動パターン / exe: 能力値・耐性・ドロップ・AI)
    exe = load_exe_enemies(g.root)
    enemies = []
    for eid in range(100, 10000):
        nm = g.both("Enemy.tsv", eid)
        if not nm["ja"] or nm["ja"] in ("END", "名前") or (eid not in exe and nm["ja"].startswith("？")):
            continue
        desc = g.both("EnemyDesc.tsv", eid)
        x = exe.get(eid, {})
        ai = [i for i in x.get("ai", []) if isinstance(i, int) and (i in enemy_spells or 10 <= i < 20)]
        matched = match_spells(desc["ja"], enemy_spells)
        spell_ids = list(dict.fromkeys(ai + matched))
        rec = {"id": eid, "name": nm, "boss": eid >= 7000, "desc": desc, "spellIds": spell_ids,
               "autoAttack": "auto" in x.get("ai", []) or 10 in x.get("ai", []) or 11 in x.get("ai", [])}
        st = x.get("status") or []
        main = next((s for s in st if s["cond"] in (1, None)), st[0] if st else None)
        if main:
            v = main["values"]
            rec["lv"] = v[0]
            rec["stats"] = dict(zip(["HP", "攻撃", "魔力", "防御", "精神", "敏捷", "命中", "回避"], v[1:9]))
            rec["exp"], rec["gold"] = v[9], v[10]
            re_ = next((s for s in st if s["cond"] == 2), None)
            if re_ and re_ is not main:
                rec["rematch"] = {"exp": re_["values"][9], "gold": re_["values"][10]}
        if x.get("element"):
            rec["element"] = dict(zip(ELEMENTS.values(), x["element"]))
            rec["ailment"] = dict(zip(AILMENTS, x["ailment"]))
            rec["debuff"] = dict(zip(DEBUFFS, x["debuff"]))
            rec["race"] = [RACES[i] for i, f in enumerate(x["race"] or []) if f]
            rec["drops"] = [{"item": it, "rate": r} for it, r in (x.get("drops") or [])]
        if not exe and eid < 7000:
            continue
        enemies.append(rec)
    out["enemies"] = enemies
    used = {i for e in enemies for i in e["spellIds"] if i >= 20}
    out["enemySpells"] = [enemy_spells[i] for i in sorted(enemy_spells) if i in used]

    # --- バフ・状態異常
    buff, buff_en = g.tbl("Buff.tsv"), g.tbl("Buff.tsv", "EN")
    buffs = []
    for i in range(10, len(buff)):
        n, d = clean(buff.get(i, 0)), clean(buff.get(i, 1))
        if n and d and not re.fullmatch(r"\d+", d):
            buffs.append({"id": i, "name": {"ja": n, "en": clean(buff_en.get(i, 0))},
                          "desc": {"ja": d, "en": clean(buff_en.get(i, 1))}})
    out["buffs"] = buffs

    # --- スペルの基本効果 (exe のスペルクラスが持つ付与バフ表)
    fx = load_exe_spell_effects(g.root)
    skill_tbl, skill_en = g.tbl("Skill.tsv"), g.tbl("Skill.tsv", "EN")
    bname = lambda i: {"ja": clean(buff.get(i, 0)), "en": clean(buff_en.get(i, 0))}
    def cond_rec(c, owner):
        if c.startswith("skill:"):
            k = int(c[6:])
            return {"type": "skill", "id": k, "name": {"ja": clean(skill_tbl.get(k, 0)), "en": clean(skill_en.get(k, 0))},
                    **({"own": True} if k in owner else {})}
        return {"type": c}
    def attach(s, owner=frozenset()):
        r = fx.get(s["id"])
        if not r:
            return
        if r["effects"]:
            s["effects"] = [{"buff": e["buff"], "name": bname(e["buff"]), "value": e["v"][0], "sub": e["v"][1], "rate": e["v"][2],
                             **({"var": e["var"]} if e.get("var") else {})}
                            for e in r["effects"]]
        if r["conds"]:
            s["condEffects"] = [{"cond": [cond_rec(c, owner) for c in g_["cond"]],
                                 "changes": [{**ch, "name": bname(ch["buff"])} for ch in g_["changes"]]} for g_ in r["conds"]]
    for c in out["characters"]:
        owner = frozenset(k["id"] for k in c["skills"])
        for s in c["spells"]:
            attach(s, owner)
    for s in out["learnables"] + out["commonActions"] + out["enemySpells"]:
        attach(s)
    for s in out["learnables"] + out["commonActions"] + out["enemySpells"]:
        attach(s)

    out["meta"] = {
        "elements": {ELEMENTS[i]: ELEMENTS_EN.get(i, "") for i in ELEMENTS},
        "powerStats": POWER_STATS,
        "defStats": DEF_STATS,
        "ailments": AILMENTS, "debuffs": DEBUFFS, "races": RACES, "categories": CATEGORIES, "equipStats": EQUIP_STATS,
        "terms": game_terms(g),
    }
    return out


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def match_keys(name: str) -> list[str]:
    """説明文中での表記ゆれ候補: 完全名 / 「」を外した名前 / 符名を除いた「技名」部分。"""
    keys = [name]
    core = name.strip("「」")
    if len(core) >= 3:
        keys.append(core)
    m = re.search(r"「(.{3,}?)」", name)
    if m:
        keys += [m.group(0), m.group(1)]
    return keys


def canon(name: str) -> str:
    m = re.search(r"「(.{3,}?)」", name)
    return m.group(1) if m else name.strip("「」")


def match_spells(text: str, enemy_spells: dict) -> list[int]:
    """ボス行動説明文に名前が出てくるスペルを拾う。
    同名 (表記ゆれ含む) の候補が複数あれば、ボス専用 (ID>=1500) を優先し ID が近いものを選ぶ。"""
    if not text:
        return []
    t = norm(text)
    groups: dict[str, list[int]] = {}
    for sid, s in enemy_spells.items():
        n = norm(s["name"]["ja"])
        if len(n) < 2 or n in ATTACK_NAMES:
            continue
        keys = [n] if n.endswith(("！", "!")) else match_keys(n)
        if any(k in t for k in keys):
            groups.setdefault(canon(n), []).append(sid)
    # 短い名前が長い名前の一部としてしか出てこない場合は除外 (例: 「X」 と 「X改」)
    names = sorted(groups, key=len, reverse=True)
    kept = []
    for n in names:
        if any(n in k and t.count(n) <= t.count(k) for k in kept):
            continue
        kept.append(n)
    uniq = [groups[n][0] for n in kept if len(groups[n]) == 1 and groups[n][0] >= 1500]
    pool = uniq or [i for n in kept for i in groups[n] if i >= 1500] or [0]
    center = statistics.median(pool)
    ids = []
    for n in kept:
        cands = groups[n]
        boss = [i for i in cands if i >= 1500]
        ids.append(min(boss or cands, key=lambda i: abs(i - center)))
    return sorted(set(ids))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_GAME
    g = Game(root)
    data = build(g)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import patches
    data["patches"] = patches.build_patches(root, data)
    os.makedirs(OUT_DIR, exist_ok=True)
    for key in ("characters", "learnables", "training", "commonActions",
                "enemySpells", "enemies", "items", "equips", "buffs", "meta", "patches"):
        with open(os.path.join(OUT_DIR, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump(data[key], f, ensure_ascii=False, separators=(",", ":"))
    print("characters", len(data["characters"]),
          "spells", sum(len(c["spells"]) for c in data["characters"]),
          "skills", sum(len(c["skills"]) for c in data["characters"]),
          "learnables", len(data["learnables"]),
          "enemies", len(data["enemies"]), "equips", len(data["equips"]["sub"]), "items", len(data["items"]),
          "enemySpells", len(data["enemySpells"]),
          "buffs", len(data["buffs"]), "patches", len(data["patches"]))


if __name__ == "__main__":
    main()
