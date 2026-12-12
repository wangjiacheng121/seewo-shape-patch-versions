import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""验证几何运算所需 MemberRef/MethodDef token 在白板5原版中是否有效。"""
import dnfile

P = os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
pe = dnfile.dnPE(P)
mdt = pe.net.mdtables

TOKENS = [
    0x0A0000A5,  # get_Count
    0x0A0000A6,  # get_Item
    0x0A00007B,  # op_Subtraction (Point)
    0x0A000B7C,  # CrossProduct
    0x0A000081,  # Abs
    0x0A00008D,  # LengthSquared
    0x0600112A,  # CreateShapeElement
    0x040006D0,  # CS$<>8__locals1 (SetStateMachine helper 用)
]

for t in TOKENS:
    tbl = t >> 24
    rid = t & 0xFFFFFF
    try:
        if tbl == 0x0A:
            m = mdt.MemberRef[rid - 1]
            cls = str(m.Class)
            nm = str(m.Name)
            print(f"0x{t:08X} MemberRef  {cls}::{nm}")
        elif tbl == 0x06:
            m = mdt.MethodDef[rid - 1]
            print(f"0x{t:08X} MethodDef  {m.Name}")
        elif tbl == 0x04:
            f = mdt.Field[rid - 1]
            print(f"0x{t:08X} Field  {f.Name}")
        else:
            print(f"0x{t:08X} table=0x{tbl:X}")
    except Exception as e:
        print(f"0x{t:08X} ERROR {e}")
