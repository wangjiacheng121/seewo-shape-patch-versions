import os

HERE = os.path.dirname(os.path.abspath(__file__))
# -*- coding: utf-8 -*-
"""全面验证 v7：PE 结构、CreateShapeElement 新方法体、MoveNext 等长区。"""
import struct
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

P = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v7.patched")
pe = dnfile.dnPE(P)
data = pe.__data__
mdt = pe.net.mdtables

print("=== PE 节 ===")
pe_off = struct.unpack_from("<I", data, 0x3C)[0]
num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
sec_tab = pe_off + 24 + opt_size
for i in range(num_sec):
    o = sec_tab + i * 40
    name = bytes(data[o:o + 8]).rstrip(b"\x00").decode("ascii", "replace")
    vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, o + 8)
    print("  %-8s vsize=0x%X vaddr=0x%X raw=0x%X+0x%X end=0x%X" %
          (name, vsize, vaddr, rawptr, rawsize, rawptr + rawsize))
print("  filesize=0x%X" % len(data))

print("\n=== CreateShapeElement (rid=4394) 新方法体 ===")
m = mdt.MethodDef[4394 - 1]
off = pe.get_offset_from_rva(m.Rva)
hdr = bytes(data[off:off + 12])
cs = int.from_bytes(hdr[4:8], "little")
local_sig = int.from_bytes(hdr[8:12], "little")
print("  RVA=0x%X off=0x%X hdr=%s codesize=0x%X localsig=0x%X" %
      (m.Rva, off, hdr.hex(), cs, local_sig))

body = read_method_body_from_bytes(data[off:off + 12 + cs])
ins_list = list(body.instructions)
for ins in ins_list:
    op = str(ins.opcode)
    operand = ins.operand
    extra = ""
    if isinstance(operand, int):
        target = ins.offset + ins.size + operand
        extra = "-> IL_%04X (rel=%d)" % (target & 0xFFFF, operand)
    elif hasattr(operand, "rid"):
        extra = "rid=%d" % operand.rid
    elif isinstance(operand, (list, tuple)):
        extra = "[" + ", ".join(str(x.value if hasattr(x, 'value') else x) for x in operand[:4]) + "]"
    elif operand is not None:
        extra = str(operand)
    print("  IL_%04X: %-14s %s" % (ins.offset, op, extra))

print("\n=== MoveNext 等长区 ===")
moff = 0x3ADC8
body2 = read_method_body_from_bytes(data[moff:moff + 0x8000])
for ins in body2.instructions:
    if not (0x1F0 <= ins.offset < 0x260):
        continue
    op = str(ins.opcode)
    operand = ins.operand
    extra = ""
    if isinstance(operand, int):
        extra = "-> IL_%04X (rel=%d)" % ((ins.offset + ins.size + operand) & 0xFFFF, operand)
    elif hasattr(operand, "rid"):
        extra = "rid=%d" % operand.rid
    elif isinstance(operand, (list, tuple)):
        extra = "[" + ", ".join(str(x.value if hasattr(x, 'value') else x) for x in operand[:4]) + "]"
    print("  IL_%04X: %-14s %s" % (ins.offset, op, extra))
