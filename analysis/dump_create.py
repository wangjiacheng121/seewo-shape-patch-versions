import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""查看 CreateShapeElement 本地函数的方法体大小与 IL，评估在其中加曲率判定的可行性。"""
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

P = os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
pe = dnfile.dnPE(P)
data = pe.__data__
mdt = pe.net.mdtables

RID = 0x112A  # MethodDef rid for <Recognize>g__CreateShapeElement|2

for rid, m in enumerate(mdt.MethodDef, 1):
    if rid != RID:
        continue
    off = pe.get_offset_from_rva(m.Rva)
    fs = int.from_bytes(data[off:off + 2], "little")
    # fat header: size in high 12 bits of first 2 bytes
    hdr_words = int.from_bytes(data[off:off + 2], "little")
    hdr_size = (hdr_words >> 12) * 4
    maxstack = int.from_bytes(data[off + 2:off + 4], "little")
    cs = int.from_bytes(data[off + 4:off + 8], "little")
    local_sig = int.from_bytes(data[off + 8:off + 12], "little")
    print(f"MethodDef rid={rid} name={m.Name} RVA=0x{m.Rva:X} off=0x{off:X}")
    print(f"  flags=0x{fs:X} hdr_size={hdr_size} maxstack={maxstack} codesize=0x{cs:X} localsig=0x{local_sig:X}")

    body = read_method_body_from_bytes(data[off:off + 0x4000])
    for ins in body.instructions:
        op = str(ins.opcode)
        operand = ins.operand
        extra = ""
        if hasattr(operand, "rid"):
            extra = f"rid={operand.rid}"
        elif isinstance(operand, (list, tuple)):
            extra = "[" + ", ".join(str(x.value if hasattr(x, 'value') else x) for x in operand[:6]) + "]"
        elif operand is not None:
            extra = str(operand)
        print(f"  IL_{ins.offset:04X}: {op:14s} {extra}")
