import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""分析 MoveNext 全部分支，评估插入 84 字节的影响。"""
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

P = os.path.join(HERE, "backup", "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
pe = dnfile.dnPE(P)
data = pe.__data__
OFF = 0x3ADC8
body = read_method_body_from_bytes(data[OFF:OFF + 0x8000])
ins_list = list(body.instructions)

INSERT_AT = 0x1F4
OLD_LEN = 0x5A
NEW_LEN = 174
DELTA = NEW_LEN - OLD_LEN
AFTER = INSERT_AT + OLD_LEN  # 0x24E

branches = []
for ins in ins_list:
    op = str(ins.opcode)
    operand = ins.operand
    if not isinstance(operand, int):
        continue
    # 判断是否为分支指令：短分支/长分支/leave/switch 除外
    if op.startswith("br") or op.startswith("bl") or op.startswith("bg") or op == "leave" or op.startswith("leave"):
        target = ins.offset + ins.size + operand
        branches.append((ins.offset, ins.size, op, operand, target))

print("分支总数:", len(branches))
cross = []
for off, size, op, rel, target in branches:
    # 起点在插入点之前，目标在插入区之后 -> 需要 +DELTA
    a_before = off < AFTER
    t_after = target >= AFTER
    a_after = off >= AFTER
    t_before = target < INSERT_AT
    if (a_before and t_after) or (a_after and t_before):
        cross.append((off, size, op, target))
        print("  跨插入点 IL_%04X %-10s size=%d target=IL_%04X" % (off, op, size, target))

print("跨插入点分支数:", len(cross))
print("\n插入后 codesize: 0x363 + %d = 0x%X" % (DELTA, 0x363 + DELTA))
