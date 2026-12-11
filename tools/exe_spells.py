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

FACTORY_CMP = re.compile(rb"[\x81\x83]\xbd\x88\x38\x01\x00")  # cmp dword ptr [rbp+0x13888], imm32 / imm8 (ID < 128)
BUFF_TABLE = 0xc38d4


def spell_ctor(x: Exe, at: int) -> int | None:
    calls = []
    for ins in x.md.disasm(x.text[x.off(at):x.off(at) + 220], at):
        if ins.mnemonic == "call":
            calls.append(int(ins.op_str, 16))
        if len(calls) == 3:
            return x.thunk(calls[2])
    return None


HAS_SKILL = 0x1411d3790  # (キャラ, スキルID) → 所持数


def ctor_effects(x: Exe, ctor: int) -> list[dict]:
    """付与バフ表への書き込みを、その時点で有効な分岐条件つきで列挙する。

    条件 (ジャンプ先までの区間に適用):
      cmp [戦闘+0x5e0d8], 0x64 / jge  → 味方が使用 (行動者番号 < 100)
      cmp [戦闘+0x5e0d8], 0x65 / jl   → 敵が使用 (行動者番号 >= 101)
      mov edx, N; call HasSkill; cmp eax, 1 / jl → スキル N 所持
    その他の分岐は "other"。"""
    out, idx, fld, val, ecx = [], None, None, None, None
    snap: list[dict] = [{}]
    regs: dict[str, tuple[str, int]] = {}  # 64bit レジスタ → ("i", バフID) / ("f", 項目)

    def r64(r: str) -> str:
        return {"eax": "rax", "ecx": "rcx", "edx": "rdx", "r8d": "r8", "r9d": "r9"}.get(r, r)

    def slot(mem: str):
        """[A + B] / [A + B + 0xc38d4] → (バフID, 項目)。レジスタから決まらなければ直近の値。"""
        ps = [r64(q.strip()) for q in mem.strip("[]").split("+") if not q.strip().startswith("0x")]
        rs = snap[0]  # 命令実行前のレジスタ状態
        b = next((rs[q][1] for q in ps if rs.get(q, ("",))[0] == "i"), idx)
        f = next((rs[q][1] for q in ps if rs.get(q, ("",))[0] == "f"), fld)
        return b, f

    def sint(v: int) -> int:
        return v - (1 << 32) if v >= 1 << 31 else v
    stack: list[tuple[int, str | None]] = []
    prev: list = []
    for ins in x.func(ctor):
        stack = [c for c in stack if ins.address < c[0]]
        m, s = ins.mnemonic, ins.op_str
        dst = s.split(",")[0].strip()
        before = dict(regs); snap[0] = before
        if m not in ("cmp", "test", "push") and not m.startswith("j") and "[" not in dst:
            regs.pop(r64(dst), None)  # 書き換えられたレジスタの追跡を破棄 (imul/lea 側で再設定)
        if m == "call":
            regs.clear()
        if m.startswith("j") and m != "jmp":
            tgt = int(s, 16) if s.startswith("0x") else None
            label = "other"
            p1 = prev[-1].op_str if prev else ""
            if "0x5e0d8]" in p1:
                k = int(p1.split(", ")[-1], 0)
                label = "player" if (k == 0x64 and m == "jge") else "enemy" if (k >= 0x64 and m == "jl") else "other"
            elif p1 in ("eax, 1", "rax, 1") and len(prev) >= 2 and prev[-2].mnemonic == "call" \
                    and x.thunk(int(prev[-2].op_str, 16)) == HAS_SKILL and m == "jl":
                sk = next((int(q.op_str.split(", ")[1], 0) for q in reversed(prev[-6:])
                           if q.mnemonic == "mov" and q.op_str.startswith("edx, ") and q.op_str.split(", ")[1].startswith(("0x", "1", "2", "3", "4", "5", "6", "7", "8", "9"))), None)
                label = f"skill:{sk}" if sk else "other"
            elif "+ 0x38], 0" in p1:
                label = None  # キャラ存在チェック (条件として扱わない)
            if tgt and tgt > ins.address:
                stack.append((tgt, label))
        if m == "imul" and prev:
            # mov e?x, 0xc; imul r?x, r?x, バフID  /  mov e?x, 4; imul r?x, r?x, 項目
            r = re.fullmatch(r"(r\w+), \1, (0x[0-9a-f]+|\d+)", s)
            pm = re.fullmatch(r"e?(\w+), (0xc|4)", prev[-1].op_str) if prev[-1].mnemonic == "mov" else None
            if r and pm and r64(pm.group(0).split(",")[0]) == r.group(1):
                if r.group(1) == "rax":
                    val = None  # mov eax, 0xc は添字計算用 (代入値ではない)
                if pm.group(2) == "0xc":
                    idx = int(r.group(2), 0); regs[r.group(1)] = ("i", idx)
                else:
                    fld = int(r.group(2), 0); regs[r.group(1)] = ("f", fld)
        if m == "lea" and "0xc38d4]" in s:
            d, mem = s.split(", ", 1)
            ps = [r64(q.strip()) for q in mem.split("[")[1].rstrip("]").split("+") if not q.strip().startswith("0x")]
            hit = next((before[q] for q in ps if before.get(q, ("",))[0] == "i"), None)
            if hit:
                regs[d] = hit
        lin = val is not None and val[0] == "lin"  # ("lin", 係数, 定数, 読み出し元): eax = 係数*現在値 + 定数
        if m == "mov" and re.fullmatch(r"ecx, (0x[0-9a-f]+|\d+)", s):
            ecx = int(s.split(", ")[1], 0)
        if m in ("add", "sub") and re.fullmatch(r"eax, (0x[0-9a-f]+|\d+)", s):
            v = sint(int(s.split(", ")[1], 0)) * (-1 if m == "sub" else 1)
            val = ("lin", val[1], val[2] + v, val[3]) if lin else ("add", v)
        elif m == "mov" and re.fullmatch(r"eax, (0x[0-9a-f]+|\d+)", s):
            val = ("mov", sint(int(s.split(", ")[1], 0)))
        elif m in ("inc", "dec") and s == "eax":
            d = 1 if m == "inc" else -1
            val = ("lin", val[1], val[2] + d, val[3]) if lin else ("add", d)
        elif m in ("add", "sub") and s == "eax, edx" and prev and (prev[-1].mnemonic == "cdq" or prev[-1].op_str.startswith("edx, ")):
            pass  # 符号付き除算の丸め補正 (cdq; and edx, 2^n-1; add eax, edx; sar eax, n)
        elif m == "sar" and re.fullmatch(r"eax, \d+", s):
            k = 2 ** int(s.split(", ")[1])
            val = ("lin", val[1] / k, val[2] / k, val[3]) if lin else ("half", 0) if k == 2 else val
        elif m == "idiv" and s == "ecx" and lin and ecx:
            val = ("lin", val[1] / ecx, val[2] / ecx, val[3])  # 例: v/3 + v = 33%上昇
        elif m == "imul" and re.fullmatch(r"eax, eax, (0x[0-9a-f]+|\d+)", s) and lin:
            k = int(s.split(", ")[2], 0); val = ("lin", val[1] * k, val[2] * k, val[3])
        elif m == "mov" and re.fullmatch(r"eax, dword ptr \[r\w\w? \+ r\w\w?\]", s):
            val = ("lin", 1, 0, slot(s.split(", ", 1)[1].split("ptr ")[1]))  # 現在値の読み出し
        elif m == "mov" and re.fullmatch(r"eax, dword ptr \[rbp \+ 0x\w+\]", s):
            val = ("var", 1)  # 引数をそのまま代入
        elif m == "neg" and s == "eax" and val and val[0] == "var":
            val = ("var", -val[1])
        elif m in ("add", "sub") and re.fullmatch(r"eax, (e?(dx|cx)|r8d|r9d|dword ptr \[rbp \+ 0x\w+\])", s) and lin:
            val = ("var", -1 if m == "sub" else 1)  # 実行時の引数で増減 (静的には不定)
        elif m == "add" and re.fullmatch(r"eax, dword ptr \[r\w\w? \+ r\w\w?\]", s) and lin and val[3] == slot(s.split("ptr ")[1]):
            val = ("lin", val[1] + 1, val[2], val[3])  # 同じ項目を足し込む
        elif m == "mov" and re.fullmatch(r"dword ptr \[r\w\w? \+ r\w\w?\], (0x[0-9a-f]+|\d+)", s):
            # 即値の直接代入 (mov dword ptr [rax + rcx], 0x64)
            b, f = slot(s.split("ptr ")[1].split("],")[0] + "]")
            out.append({"buff": b, "field": f, "op": "mov", "value": sint(int(s.split(", ")[1], 0)),
                        "cond": sorted({c[1] for c in stack if c[1]})})
        if m == "mov" and re.fullmatch(r"dword ptr \[r\w\w? \+ r\w\w?\], eax", s) and val:
            b, f = slot(s.split("ptr ")[1].split("],")[0] + "]")
            cond = sorted({c[1] for c in stack if c[1]})
            ops = [val[:2]]
            if val[0] == "lin":
                if val[3] != (b, f) and val[3][0] is not None:
                    ops = [("copy", list(val[3]))]  # 別バフの値を写す (例: リラックス → ハイリラックス)
                else:
                    ops = ([("mul", round(val[1], 10))] if val[1] != 1 else []) + ([("add", int(val[2]))] if val[2] or val[1] == 1 else [])
            if b is not None and f is not None:
                for op, v in ops:
                    out.append({"buff": b, "field": f, "op": op, "value": v, "cond": cond})
            val = None
        prev.append(ins)
    return out


def merge(raw: list[dict]) -> list[dict]:
    """条件なし分は (バフ) ごとに [効果量, 補助値, 付与率] へ合算。
    条件付き分は条件の組ごとに、項目単位の変更 (加算/代入/半減) として残す。"""
    base: dict[int, dict] = {}
    conds: dict[tuple, dict] = {}
    for r in raw:
        if r["buff"] is None or r["field"] is None:
            continue
        if not r["cond"]:
            e = base.setdefault(r["buff"], {"buff": r["buff"], "v": [0, 0, 0]})
            if r["op"] == "mov":
                e["v"][r["field"]] = r["value"]
            elif r["op"] == "add":
                e["v"][r["field"]] += r["value"]
            elif r["op"] == "half":
                e["v"][r["field"]] //= 2
            elif r["op"] == "mul":
                e["v"][r["field"]] = int(e["v"][r["field"]] * r["value"] + (1e-6 if e["v"][r["field"]] >= 0 else -1e-6))
            elif r["op"] == "var":
                e.setdefault("var", [0, 0, 0])[r["field"]] = r["value"]
            elif r["op"] == "copy":
                src = base.get(r["value"][0])
                e["v"][r["field"]] = src["v"][r["value"][1]] if src else 0
            continue
        key = tuple(c for c in r["cond"] if not (c == "player" and any(k.startswith("skill:") for k in r["cond"])))
        g = conds.setdefault(key, {"cond": list(key), "changes": {}})
        ch = g["changes"].setdefault(r["buff"], {"buff": r["buff"], "add": [0, 0, 0], "set": [None, None, None], "mul": [1, 1, 1], "copy": [None, None, None]})
        f = r["field"]
        if r["op"] == "add":
            ch["add"][f] += r["value"]
        elif r["op"] == "mov":
            ch["set"][f], ch["add"][f] = r["value"], 0
        elif r["op"] == "half":
            ch["mul"][f] *= 0.5
        elif r["op"] == "mul":
            ch["mul"][f] = round(ch["mul"][f] * r["value"], 10)
        elif r["op"] == "copy":
            ch["copy"][f], ch["add"][f] = r["value"], 0
    eff = [e for e in base.values() if any(e["v"]) or e.get("var")]
    groups = [{"cond": g["cond"], "changes": list(g["changes"].values())} for g in conds.values()]
    return eff, groups


def extract(exe_path: str) -> dict[int, dict]:
    x = Exe(exe_path)
    res = {}
    for m in FACTORY_CMP.finditer(x.text):
        at = x.base + x.tv + m.start()
        ins = next(x.md.disasm(x.text[m.start():m.start() + 10], at))
        sid = int(ins.op_str.split(",")[1], 0)
        ctor = spell_ctor(x, at)
        if ctor is None:
            continue
        eff, groups = merge(ctor_effects(x, ctor))
        if eff or groups:
            res[sid] = {"effects": eff, "conds": groups}
    return res
