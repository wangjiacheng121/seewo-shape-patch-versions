import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""直接解析 CLI 元数据流头，读取 #Blob，解析 localsig。"""
import struct

P = os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
data = open(P, "rb").read()

pe_off = struct.unpack_from("<I", data, 0x3C)[0]
opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
# CLI header: data directory 14 (COM descriptor) at opt header + 96 + 14*8
cli_rva = struct.unpack_from("<I", data, pe_off + 24 + 96 + 14 * 8)[0]
print("PE=0x%X CLI RVA=0x%X" % (pe_off, cli_rva))

# RVA -> file offset: use .text section
sec_tab = pe_off + 24 + opt_size
num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
sections = []
for i in range(num_sec):
    o = sec_tab + i * 40
    name = data[o:o + 8].rstrip(b"\x00").decode("ascii", "replace")
    vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, o + 8)
    sections.append((name, vaddr, vsize, rawptr, rawsize))


def rva2off(rva):
    for name, vaddr, vsize, rawptr, rawsize in sections:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            return rawptr + (rva - vaddr)
    raise ValueError("rva 0x%X not mapped" % rva)


cli_off = rva2off(cli_rva)
md_rva = struct.unpack_from("<I", data, cli_off + 8)[0]
md_off = rva2off(md_rva)
print("CLI off=0x%X md RVA=0x%X off=0x%X" % (cli_off, md_rva, md_off))

# metadata root: sig(4) major(2) minor(2) reserved(4) versionlen(4) version... flags(2) streams(2)
ver_len = struct.unpack_from("<I", data, md_off + 12)[0]
p = md_off + 16 + ver_len
flags, nstreams = struct.unpack_from("<HH", data, p)
p += 4
print("versionlen=%d streams=%d" % (ver_len, nstreams))

streams = {}
for i in range(nstreams):
    soff, ssize = struct.unpack_from("<II", data, p)
    p += 8
    # name null-terminated, padded to 4
    end = data.index(b"\x00", p)
    name = data[p:end].decode("ascii", "replace")
    p = end + 1
    while (p - md_off) % 4 != 0:
        p += 1
    streams[name] = (soff, ssize)
    print("  stream %-10s off=0x%X size=0x%X abs=0x%X" % (name, soff, ssize, md_off + soff))

boff, bsize = streams["#Blob"]
base = md_off + boff
raw = bytes(data[base:base + bsize])


def read_compressed(buf, pos):
    b0 = buf[pos]
    if b0 & 0x80 == 0:
        return b0, pos + 1
    if b0 & 0xC0 == 0x80:
        return ((b0 & 0x3F) << 8) | buf[pos + 1], pos + 2
    return ((b0 & 0x1F) << 24) | (buf[pos + 1] << 16) | (buf[pos + 2] << 8) | buf[pos + 3], pos + 4


def parse_localsig(idx):
    pos = idx
    n, pos = read_compressed(raw, pos)
    if n == 0:
        return 0
    _, pos = read_compressed(raw, pos)  # calling convention
    for _ in range(n):
        t = raw[pos]
        pos += 1
        if t in (0x11, 0x12):  # VALUETYPE / CLASS + coded index
            _, pos = read_compressed(raw, pos)
        elif t == 0x1D:  # SZARRAY
            _, pos = read_compressed(raw, pos)
    return n


for idx in (0x292, 0x294, 0x290, 0x296):
    try:
        print("localsig 0x%X count=%d" % (idx, parse_localsig(idx)))
    except Exception as e:
        print("localsig 0x%X ERR %s" % (idx, e))

print("blob size=0x%X tail=%s" % (bsize, raw[-16:].hex()))
