import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""反汇编白板5 Recognize 状态机 MoveNext，对比原版 / v4，并解析关键 token。"""
import sys
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

PATHS = {
    "ORIG": os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146"),
    "V4": os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v4.patched"),
}
TARGET_OFF = 0x3ADC8

# 需要解析的字段 token
FIELD_TOKS = [0x040006B3, 0x040006C2, 0x040006C4, 0x040006C6]
MEMBER_TOKS = [0x0A0000A5, 0x0600112A]

for label, path in PATHS.items():
    print("=" * 90)
    print(label, path)
    pe = dnfile.dnPE(path)
    data = pe.__data__
    mdt = pe.net.mdtables

    # token -> 名称
    def field_name(rid):
        try:
            f = mdt.Field[rid - 1]
            owner = "?"
            for t in mdt.TypeDef:
                fl = [r.row_index for r in t.FieldList]
                if fl and min(fl) <= rid <= max(fl):
                    owner = str(t.TypeNamespace) + "." + str(t.TypeName)
                    break
            return f"{owner}::{f.Name}"
        except Exception as e:
            return f"<err {e}>"

    def member_name(rid, table):
        try:
            if table == 0x0A:
                m = mdt.MemberRef[rid - 1]
                cls = str(m.Class) if hasattr(m, "Class") else "?"
                return f"MemberRef {cls}::{m.Name}"
            else:
                m = mdt.MethodDef[rid - 1]
                return f"MethodDef {m.Name}"
        except Exception as e:
            return f"<err {e}>"

    print("\n--- token 解析 ---")
    for t in FIELD_TOKS:
        print(f"  0x{t:08X} -> {field_name(t & 0xFFFFFF)}")
    for t in MEMBER_TOKS:
        print(f"  0x{t:08X} -> {member_name(t & 0xFFFFFF, t >> 24)}")

    # 找 offset == TARGET_OFF 的方法
    found = None
    for rid, m in enumerate(mdt.MethodDef, 1):
        off = pe.get_offset_from_rva(m.Rva)
        if off == TARGET_OFF:
            found = (rid, m, off)
            break
    if not found:
        print("未找到目标方法 offset", hex(TARGET_OFF))
        continue
    rid, m, off = found
    cs = int.from_bytes(data[off + 4:off + 8], "little")
    print(f"\nMethodDef rid={rid} name={m.Name} off=0x{off:X} codesize=0x{cs:X}")
    body = read_method_body_from_bytes(data[off:off + 0x8000])

    # 建立 offset -> instruction 索引
    ins_list = list(body.instructions)
    lo, hi = 0x1D0, 0x340
    print(f"\n--- IL {lo:X}~{hi:X} ---")
    for ins in ins_list:
        if not (lo <= ins.offset < hi):
            continue
        op = str(ins.opcode)
        operand = ins.operand
        extra = ""
        if hasattr(operand, "rid"):
            extra = f"rid={operand.rid}"
        elif isinstance(operand, (list, tuple)):
            extra = "[" + ", ".join(str(x.value if hasattr(x, 'value') else x) for x in operand[:8]) + "]"
        elif operand is not None:
            extra = str(operand)
        print(f"  IL_{ins.offset:04X}: {op:14s} {extra}")
