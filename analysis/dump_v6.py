import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""验证 v5 补丁 IL：反汇编直线代码区并核对分支目标。"""
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

PATHS = {
    "ORIG": os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146"),
    "V6": os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v6.patched"),
}
TARGET_OFF = 0x3ADC8

for label, path in PATHS.items():
    print("=" * 80)
    print(label)
    pe = dnfile.dnPE(path)
    data = pe.__data__
    body = read_method_body_from_bytes(data[TARGET_OFF:TARGET_OFF + 0x8000])
    cs = int.from_bytes(data[TARGET_OFF + 4:TARGET_OFF + 8], "little")
    print(f"codesize=0x{cs:X}")

    for ins in body.instructions:
        if not (0x1F0 <= ins.offset < 0x260):
            continue
        op = str(ins.opcode)
        operand = ins.operand
        if isinstance(operand, int):
            target = ins.offset + ins.size + operand
            extra = f"-> IL_{target:04X} (rel={operand})"
        elif hasattr(operand, "rid"):
            extra = f"rid={operand.rid}"
        elif isinstance(operand, (list, tuple)):
            extra = "[" + ", ".join(str(x.value if hasattr(x, 'value') else x) for x in operand) + "]"
        elif operand is not None:
            extra = str(operand)
        else:
            extra = ""
        print(f"  IL_{ins.offset:04X}: {op:14s} {extra}")
