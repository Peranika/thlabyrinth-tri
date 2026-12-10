"""THLabyrinth3.exe (x64 デバッグビルド) から敵データを抽出する。

敵は ID ごとに C++ クラスになっており、
  ファクトリ関数: cmp [rbp+0x5390], ID → new → コンストラクタ呼び出し
  コンストラクタ: 即値引数でセッター関数を呼ぶ
  vtable[0]: 行動決定 (AI) 関数。UseSpell(spellId, ...) を呼ぶ
という構造なので、逆アセンブルして即値を拾う。必要: pefile, capstone
"""
from __future__ import annotations

import bisect
import re
import struct

import capstone
import pefile

# 既知アドレス (ImageBase 0x140000000 基準, Ver.2026-02 の exe で確認)
FACTORY_PROBE = 0x141170538      # 敵ファクトリ関数内の命令
FACTORY_VAR = "dword ptr [rbp + 0x5390]"
SET_STATUS = 0x1428a40e0         # (Lv, HP, 攻撃, 魔力, 防御, 精神, 敏捷, 命中, 回避, EXP, GOLD)
SET_ELEMENT = 0x1428a4530        # 属性耐性 9 (炎氷風然魔霊冥物無)
SET_AILMENT = 0x1428a42b0        # 状態異常耐性 7 (猛毒麻痺鈍重衝撃恐怖沈黙即死)
SET_DEBUFF = 0x1428a43f0         # 能力低下耐性 7
SET_DROP = 0x1428a3840           # (アイテム, 確率/10000) × 6
SET_RACE = 0x1428a3b00           # 種族フラグ 14
USE_SPELL_THUNK = 0x141026ae1
AUTO_ATTACK_THUNK = 0x14100f643  # 能力値から近接/弾幕通常攻撃を選ぶ関数


class Exe:
    def __init__(self, path: str):
        self.data = open(path, "rb").read()
        self.pe = pefile.PE(data=self.data, fast_load=True)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        t = [s for s in self.pe.sections if s.Name.startswith(b".text\0")][0]
        self.tv, self.text = t.VirtualAddress, self.data[t.PointerToRawData:t.PointerToRawData + t.SizeOfRawData]
        p = [s for s in self.pe.sections if s.Name.startswith(b".pdata")][0]
        raw = self.data[p.PointerToRawData:p.PointerToRawData + p.Misc_VirtualSize]
        fs = sorted({struct.unpack_from("<II", raw, i) for i in range(0, len(raw) - 11, 12)} - {(0, 0)})
        self.fstart = [b for b, _ in fs]
        self.fend = [e for _, e in fs]
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    def off(self, va):
        return va - self.base - self.tv

    def thunk(self, va):
        for _ in range(4):
            o = self.off(va)
            if 0 <= o < len(self.text) and self.text[o] == 0xE9:
                va = va + 5 + struct.unpack_from("<i", self.text, o + 1)[0]
            else:
                break
        return va

    def func(self, va):
        i = bisect.bisect_right(self.fstart, va - self.base) - 1
        b, e = self.fstart[i], self.fend[i]
        return list(self.md.disasm(self.text[b - self.tv:e - self.tv], self.base + b))

    def read_q(self, va):
        for s in self.pe.sections:
            if s.VirtualAddress <= va - self.base < s.VirtualAddress + s.Misc_VirtualSize:
                return struct.unpack_from("<Q", self.data, s.PointerToRawData + va - self.base - s.VirtualAddress)[0]
        return 0


IMM = r"(0x[0-9a-f]+|\d+)"


def enemy_ctors(x: Exe) -> dict[int, int]:
    """ファクトリから 敵ID → コンストラクタ を得る (各分岐の 2 番目の call)。"""
    res, cur, calls = {}, None, []
    for i in x.func(FACTORY_PROBE):
        m = re.fullmatch(re.escape(FACTORY_VAR) + ", " + IMM, i.op_str)
        if i.mnemonic == "cmp" and m:
            cur, calls = int(m.group(1), 0), []
        elif i.mnemonic == "call" and cur is not None and i.op_str.startswith("0x"):
            calls.append(x.thunk(int(i.op_str, 16)))
            if len(calls) == 3:
                res[cur] = calls[2]
    return res


def ctor_calls(x: Exe, va: int):
    """コンストラクタ内の (呼び先, 即値引数, 直前の分岐条件値) と、種族フラグの直接代入。"""
    out, regs, stack, cond, race_direct, last_imul = [], {}, {}, None, {}, None
    for i in x.func(va):
        m, o = i.mnemonic, i.op_str
        if m == "mov":
            mm = re.fullmatch(r"(\w+), " + IMM, o)
            if mm:
                regs[mm.group(1)] = int(mm.group(2), 0)
            mm = re.fullmatch(r"dword ptr \[rsp \+ (0x[0-9a-f]+)\], " + IMM, o)
            if mm:
                stack[int(mm.group(1), 16)] = int(mm.group(2), 0)
            mm = re.fullmatch(r"dword ptr \[rcx \+ rax \+ 0x16c\], " + IMM, o)
            if mm and last_imul is not None:
                race_direct[last_imul] = int(mm.group(1), 0)
        elif m == "imul":
            mm = re.fullmatch(r"rax, rax, " + IMM, o)
            last_imul = int(mm.group(1), 0) if mm else None
        elif m == "xor":
            mm = re.fullmatch(r"(\w+), \1", o)
            if mm:
                regs[mm.group(1)] = 0
        elif m == "cmp" and "[rbp + 0x100]" in o:
            mm = re.search(IMM + "$", o)
            cond = int(mm.group(1), 0) if mm else None
        elif m == "call":
            t = x.thunk(int(o, 16)) if o.startswith("0x") else None
            args = [regs.get("edx"), regs.get("r8d"), regs.get("r9d")] + [stack.get(k) for k in range(0x20, 0x80, 8)]
            while args and args[-1] is None:
                args.pop()
            out.append((t, args, cond))
            regs, stack = {}, {}
    return out, race_direct


def vtable_of(x: Exe, ctor_va: int):
    fi = x.func(ctor_va)
    vt = None
    for k, i in enumerate(fi[:-1]):
        if i.mnemonic == "lea" and "rip + " in i.op_str and fi[k + 1].op_str == "qword ptr [rax], rcx":
            vt = i.address + i.size + int(i.op_str.split("rip + ")[1].rstrip("]"), 16)
    return vt


def ai_spells(x: Exe, ctor_va: int):
    vt = vtable_of(x, ctor_va)
    if not vt:
        return []
    use, auto = x.thunk(USE_SPELL_THUNK), x.thunk(AUTO_ATTACK_THUNK)
    out, edx = [], None
    for i in x.func(x.thunk(x.read_q(vt))):
        if i.mnemonic == "mov" and re.fullmatch(r"edx, " + IMM, i.op_str):
            edx = int(i.op_str.split(", ")[1], 0)
        elif i.mnemonic == "mov" and i.op_str.startswith("edx, "):
            edx = "auto"
        elif i.mnemonic == "xor" and i.op_str == "edx, edx":
            edx = 0
        elif i.mnemonic == "call" and i.op_str.startswith("0x"):
            if x.thunk(int(i.op_str, 16)) == use and edx is not None:
                out.append(edx)
            edx = None
    return out


def extract(exe_path: str) -> dict[int, dict]:
    x = Exe(exe_path)
    targets = {x.thunk(v): v for v in (SET_STATUS, SET_ELEMENT, SET_AILMENT, SET_DEBUFF, SET_DROP, SET_RACE)}
    result = {}
    for eid, ctor in sorted(enemy_ctors(x).items()):
        calls, race_direct = ctor_calls(x, ctor)
        rec = {"status": [], "element": None, "ailment": None, "debuff": None, "drops": None, "race": None}
        for t, args, cond in calls:
            kind = targets.get(t)
            if kind == SET_STATUS and len(args) == 11 and None not in args:
                rec["status"].append({"cond": cond, "values": args})
            elif kind == SET_ELEMENT and len(args) == 9:
                rec["element"] = args
            elif kind == SET_AILMENT and len(args) == 7:
                rec["ailment"] = args
            elif kind == SET_DEBUFF and len(args) == 7:
                rec["debuff"] = args
            elif kind == SET_DROP and len(args) == 12:
                rec["drops"] = [[args[k], args[k + 1]] for k in range(0, 12, 2) if args[k]]
            elif kind == SET_RACE and len(args) == 14:
                rec["race"] = args
        if rec["race"] is None and race_direct:
            rec["race"] = [race_direct.get(k, 0) for k in range(14)]
        rec["ai"] = ai_spells(x, ctor)
        result[eid] = rec
    return result


if __name__ == "__main__":
    import json
    import sys
    r = extract(sys.argv[1])
    print(len(r))
    print(json.dumps({k: r[k] for k in list(r)[:2]}, ensure_ascii=False)[:1500])
