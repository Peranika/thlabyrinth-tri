"""DxLib DXArchive (Ver.8) の読み出し。画像抽出用。

DxLib (https://dxlib.xsrv.jp/) の DXArchive 仕様に基づく独自実装:
  ヘッダ: XOR(7バイト鍵) → ハフマン → LZ
  ファイル: XOR(ファイル毎の鍵) → [先頭/末尾 HuffmanEncodeKB KB をハフマン] → LZ
"""
from __future__ import annotations

import os
import struct
import zlib

KEY_BYTES = 7
DEFAULT_KEY = b"DXBDXARC\x00"
FILE_ATTRIBUTE_DIRECTORY = 0x10
NONE64 = 0xFFFFFFFFFFFFFFFF


def key_create(src: bytes) -> bytes:
    if len(src) < 4:
        src = src + DEFAULT_KEY
    a = zlib.crc32(src[0::2])
    b = zlib.crc32(src[1::2])
    return a.to_bytes(4, "little") + b.to_bytes(4, "little")[:3]


def xor(data: bytes, key: bytes | None, pos: int) -> bytes:
    if not key or not data:
        return bytes(data)
    k = key[pos % 7:] + key[:pos % 7]
    rep = (k * (len(data) // 7 + 1))[:len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(rep, "little")).to_bytes(len(data), "little")


# ------------------------------------------------------------ Huffman
class _Bits:
    def __init__(self, buf):
        self.b, self.byte, self.bit = buf, 0, 0

    def read(self, n):
        r = 0
        for i in range(n):
            r |= ((self.b[self.byte] >> (7 - self.bit)) & 1) << (n - 1 - i)
            self.bit += 1
            if self.bit == 8:
                self.byte += 1
                self.bit = 0
        return r


def huffman_header(press: bytes):
    bs = _Bits(press)
    orig = bs.read((bs.read(6) + 1) % 256)
    psize = bs.read((bs.read(6) + 1) % 256)
    weight = [0] * 256
    for i in range(256):
        n = (bs.read(3) + 1) * 2
        minus = bs.read(1)
        v = bs.read(n)
        weight[i] = v if i == 0 else (weight[i - 1] - v if minus else weight[i - 1] + v) & 0xFFFF
    head = bs.byte + (1 if bs.bit else 0)
    return orig, psize, weight, head


def huffman_decode(press: bytes) -> bytes:
    orig, _psize, weight, head = huffman_header(press)
    # ツリー構築 (DxLib と同じ選び方)
    w = weight + [0] * 255
    parent = [-1] * 511
    child = [[-1, -1] for _ in range(511)]
    data_num, node_num = 256, 256
    while data_num > 1:
        m1 = m2 = -1
        cnt = idx = 0
        while cnt < data_num:
            if parent[idx] != -1:
                idx += 1
                continue
            cnt += 1
            if m1 == -1 or w[m1] > w[idx]:
                m2, m1 = m1, idx
            elif m2 == -1 or w[m2] > w[idx]:
                m2 = idx
            idx += 1
        w[node_num] = w[m1] + w[m2]
        child[node_num] = [m1, m2]
        parent[m1] = parent[m2] = node_num
        node_num += 1
        data_num -= 1
    # ビットは各バイトの LSB から読む。ルート=510
    out = bytearray(orig)
    body = press[head:]
    c0 = [c[0] for c in child]
    c1 = [c[1] for c in child]
    bitpos = 0
    blen = len(body)
    bytes_ = body
    for o in range(orig):
        n = 510
        while n > 255:
            byte = bytes_[bitpos >> 3] if (bitpos >> 3) < blen else 0
            n = c1[n] if (byte >> (bitpos & 7)) & 1 else c0[n]
            bitpos += 1
        out[o] = n
    return bytes(out)


# ------------------------------------------------------------ LZ
def lz_decode(src: bytes) -> bytes:
    destsize, srcsize = struct.unpack_from("<II", src)
    keycode = src[8]
    sp, end = 9, srcsize
    out = bytearray()
    while sp < end:
        c = src[sp]
        if c != keycode:
            out.append(c)
            sp += 1
            continue
        if src[sp + 1] == keycode:
            out.append(keycode)
            sp += 2
            continue
        code = src[sp + 1]
        if code > keycode:
            code -= 1
        sp += 2
        conbo = code >> 3
        if code & 4:
            conbo |= src[sp] << 5
            sp += 1
        conbo += 4
        isz = code & 3
        if isz == 0:
            index = src[sp]; sp += 1
        elif isz == 1:
            index = src[sp] | src[sp + 1] << 8; sp += 2
        else:
            index = src[sp] | src[sp + 1] << 8 | src[sp + 2] << 16; sp += 3
        index += 1
        start = len(out) - index
        if index >= conbo:
            out += out[start:start + conbo]
        else:
            for k in range(conbo):
                out.append(out[start + k])
    return bytes(out[:destsize])


# ------------------------------------------------------------ Archive
class DXArchive:
    def __init__(self, path: str, key_string: bytes | None = None):
        self.f = open(path, "rb")
        h = self.f.read(64)
        (self.magic, self.ver, self.head_size, self.data_start, self.name_tbl, self.file_tbl,
         self.dir_tbl, self.charcode, self.flags, self.huff_kb) = struct.unpack_from("<HHIQQQQIIB", h)
        assert self.magic == 0x5844 and self.ver == 8, "DXA v8 ではありません"
        self.key_string = key_string if key_string is not None else DEFAULT_KEY
        self.key = None if self.flags & 1 else key_create(self.key_string)
        self.f.seek(0, 2)
        fsize = self.f.tell()
        self.f.seek(self.name_tbl)
        raw = xor(self.f.read(fsize - self.name_tbl), self.key, 0)
        if self.flags & 2:
            head = raw[:self.head_size]
        else:
            head = lz_decode(huffman_decode(raw))
        self.names = head[:self.file_tbl]
        self.files = head[self.file_tbl:self.dir_tbl]
        self.dirs = head[self.dir_tbl:]
        self.entries = []
        self._walk(0, [])

    def _name(self, addr):
        n = self.names[addr] * 4 + 4
        raw = self.names[addr + n:]
        raw = raw[:raw.index(0)] if 0 in raw else raw
        return raw.decode("cp932", errors="replace")

    def _upper(self, addr):
        raw = self.names[addr + 4:]
        return raw[:raw.index(0)]

    def _walk(self, dir_addr, path):
        d_addr, parent, num, fh = struct.unpack_from("<QQQQ", self.dirs, dir_addr)
        for i in range(num):
            rec = struct.unpack_from("<9Q", self.files, fh + 72 * i)
            name_addr, attr, _, _, _, data_addr, size, psize, hsize = rec
            name = self._name(name_addr)
            if attr & FILE_ATTRIBUTE_DIRECTORY:
                self._walk(data_addr, path + [(name, name_addr)])
            else:
                self.entries.append({"path": "/".join([p for p, _ in path] + [name]),
                                     "name_addr": name_addr, "dirs": path, "data": data_addr,
                                     "size": size, "psize": psize, "hsize": hsize})

    def file_key(self, e):
        if self.key is None:
            return None
        s = self.key_string + self._upper(e["name_addr"])
        for _, addr in reversed(e["dirs"]):
            s += self._upper(addr)
        return key_create(s)

    def read(self, e) -> bytes:
        key = self.file_key(e)
        size, psize, hsize = e["size"], e["psize"], e["hsize"]
        self.f.seek(self.data_start + e["data"])
        stored = psize if psize != NONE64 else size
        if hsize != NONE64:
            hb = xor(self.f.read(hsize), key, size)
            dec = huffman_decode(hb)
            kb = self.huff_kb * 1024
            if self.huff_kb != 0xFF and stored > kb * 2:
                mid = xor(self.f.read(stored - kb * 2), key, size + hsize)
                body = dec[:kb] + mid + dec[kb:kb * 2]
            else:
                body = dec
        else:
            body = xor(self.f.read(stored), key, size)
        return lz_decode(body) if psize != NONE64 else body[:size]


if __name__ == "__main__":
    import sys
    a = DXArchive(sys.argv[1], sys.argv[2].encode() if len(sys.argv) > 2 else None)
    print(len(a.entries))
    for e in a.entries[:30]:
        print(e["path"], e["size"])
