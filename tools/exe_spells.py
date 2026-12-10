"""THLabyrinth3.exe からスペルの「基本効果」(付与バフ・状態異常) を抽出する。

スペルは ID ごとに C++ クラスになっており、
  ファクトリ関数: cmp [rbp+0x13888], ID → new → (初期化) → コンストラクタ呼び出し
  コンストラクタ: this+0xc38d4 + バフID*12 の int[3] に即値を加算/代入
という構造。int[3] は [0]=効果量, [1]=補助値, [2]=付与率(%、10000 は必中扱い)。
ゲーム内のスペル詳細ではこの表を「麻痺 12800/88%」のように表示している。
コンストラクタ内の条件分岐 (スキル所持判定など) 以降の加算は "cond" として区別する。
"""
from __future__ import annotations

import re

from exe_enemies import Exe

FACTORY_CMP = re.compile(rb"\x81\xbd\x88\x38\x01\x00")  # cmp dword ptr [rbp+0x13888], imm32
BUFF_TABLE = 0xc38d4


def spell_ctor(x: Exe, at: int) -> int | None:
    calls = []
    for ins in x.md.disasm(x.text[x.off(at):x.off(at) + 220], at):
        if ins.mnemonic == "call":
            calls.append(int(ins.op_str, 16))
        if len(calls) == 3:
            return x.thunk(calls[2])
    return None


def ctor_effects(x: Exe, ctor: int) -> list[dict]:
    out, idx, fld, val, cond = [], None, None, None, False
    for ins in x.func(ctor):
        m, s = ins.mnemonic, ins.op_str
        if m.startswith("j") and m != "jmp":
            cond = True
        if m == "imul":
            r = re.fullmatch(r"r(ax|dx), r\1, (0x[0-9a-f]+|\d+)", s)
            if r:
                idx = int(r.group(2), 0)
            r = re.fullmatch(r"rcx, rcx, (\d)", s)
            if r:
                fld = int(r.group(1))
        if m in ("add", "sub", "mov") and re.fullmatch(r"eax, (0x[0-9a-f]+|\d+)", s):
            v = int(s.split(", ")[1], 0)
            val = (m, -v if m == "sub" else v)
        elif m == "inc" and s == "eax":
            val = ("add", 1)
        elif m == "dec" and s == "eax":
            val = ("add", -1)
        if m == "mov" and s == "dword ptr [rdx + rcx], eax" and val and idx is not None and fld is not None:
            out.append({"buff": idx, "field": fld, "op": val[0], "value": val[1], "cond": cond})
            val = None
    return out


def merge(raw: list[dict]) -> list[dict]:
    """(バフ, 条件の有無) ごとに値を合算して [効果量, 補助値, 付与率] にまとめる。
    条件付き (cond) はスキル所持などで追加される分で、基本効果とは別枠にする。"""
    eff: dict[tuple, dict] = {}
    for r in raw:
        e = eff.setdefault((r["buff"], r["cond"]), {"buff": r["buff"], "v": [0, 0, 0], "cond": r["cond"]})
        if r["op"] == "mov":
            e["v"][r["field"]] = r["value"]
        else:
            e["v"][r["field"]] += r["value"]
    return [e for e in eff.values() if any(e["v"])]


def extract(exe_path: str) -> dict[int, list[dict]]:
    x = Exe(exe_path)
    res = {}
    for m in FACTORY_CMP.finditer(x.text):
        at = x.base + x.tv + m.start()
        ins = next(x.md.disasm(x.text[m.start():m.start() + 10], at))
        sid = int(ins.op_str.split(",")[1], 0)
        ctor = spell_ctor(x, at)
        if ctor is None:
            continue
        eff = merge(ctor_effects(x, ctor))
        if eff:
            res[sid] = eff
    return res
