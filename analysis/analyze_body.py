# -*- coding: utf-8 -*-
"""分析方法体结构: 末尾padding、EH表、可用空间"""
import dnfile, struct
from dncil.cil.body.reader import read_method_body_from_bytes

DLL = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"
pe = dnfile.dnPE(DLL)
data = pe.__data__
off = 0x3ADC8

fs = struct.unpack_from("<H", data, off)[0]
maxstack = struct.unpack_from("<H", data, off+2)[0]
cs = struct.unpack_from("<I", data, off+4)[0]
local_sig = struct.unpack_from("<I", data, off+8)[0]
print(f"flags=0x{fs:X} maxstack={maxstack} codesize={cs} localsig=0x{local_sig:X}")
hdr_size = 12 + (4 if (fs & 8) else 0)
body_start = off + hdr_size
print(f"header size={hdr_size}, body_start=0x{body_start:X}, body_end=0x{body_start+cs:X}")

# 末尾字节
tail = data[body_start+cs-40:body_start+cs+80]
print("tail hex:", " ".join(f"{b:02X}" for b in tail[:40]))
print("after codesize:", " ".join(f"{b:02X}" for b in tail[40:]))

# 完整IL列表(末尾部分)
body = read_method_body_from_bytes(data[off:off+0x2000])
ins = list(body.instructions)
print("\n=== 末尾 IL (0x340+) ===")
for x in ins:
    if x.offset < 0x340:
        continue
    operand = x.operand
    extra = ""
    if hasattr(operand, "rid"):
        extra = f"rid={operand.rid}"
    elif operand is not None:
        extra = str(operand)
    print(f"  IL_{x.offset:04X} (file {off+x.offset:06X}): {str(x.opcode):14s} {extra}")

# switch 跳转表当前值
sw_file = 0x3B019
n = struct.unpack_from("<I", data, sw_file)[0]
print(f"\nswitch count={n}")
for i in range(n):
    rel = struct.unpack_from("<i", data, sw_file+4+i*4)[0]
    print(f"  case {i}: rel={rel}, target IL = 0x{0x250+5+4*n+rel:X}, file=0x{off+0x250+5+4*n+rel:X}")
