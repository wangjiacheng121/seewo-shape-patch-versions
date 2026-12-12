# -*- coding: utf-8 -*-
"""分析 Cvte.Paint.Shell.dll 中 FastCreateShapeInkRecognizerMode.Recognize 的 IL 结构"""
import os
import sys
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

DLL = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"

pe = dnfile.dnPE(DLL)
data = pe.__data__
mdt = pe.net.mdtables


def type_of(rid):
    for t in mdt.TypeDef:
        ml = [r.row_index for r in t.MethodList]
        if ml and min(ml) <= rid <= max(ml):
            return str(t.TypeNamespace) + "." + str(t.TypeName)
    return "?"


# 列出目标类型的方法
for rid, m in enumerate(mdt.MethodDef, 1):
    owner = type_of(rid)
    if "FastCreateShapeInkRecognizerMode" not in owner:
        continue
    name = str(m.Name)
    print(f"rid={rid} {owner}.{name} RVA={m.Rva}")
    if name != "Recognize":
        continue
    off = pe.get_offset_from_rva(m.Rva)
    fs = int.from_bytes(data[off:off+2], "little")
    cs = int.from_bytes(data[off+4:off+8], "little")
    print(f"  method head off=0x{off:X} flags=0x{fs:X} codesize={cs}")
    body = read_method_body_from_bytes(data[off:off+0x8000])
    for ins in body.instructions:
        op = str(ins.opcode)
        operand = ins.operand
        extra = ""
        if hasattr(operand, "rid"):
            extra = f"rid={operand.rid}"
        elif isinstance(operand, (list, tuple)):
            extra = "[" + ", ".join(str(x.value if hasattr(x,'value') else x) for x in operand[:8]) + "]"
        elif operand is not None:
            extra = str(operand)
        print(f"  IL_{ins.offset:04X}: {op:14s} {extra}")
