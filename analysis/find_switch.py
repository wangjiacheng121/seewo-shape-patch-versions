# -*- coding: utf-8 -*-
"""找到状态机 MoveNext 中的 switch IL，输出跳转表与分支"""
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


# 1) 找所有 MoveNext，按 codesize 排序，重点看大于 1000 字节的
cands = []
for rid, m in enumerate(mdt.MethodDef, 1):
    if str(m.Name) != "MoveNext":
        continue
    if not m.Rva:
        continue
    off = pe.get_offset_from_rva(m.Rva)
    cs = int.from_bytes(data[off+4:off+8], "little")
    owner = type_of(rid)
    if cs > 300:
        cands.append((cs, rid, off, owner))
cands.sort(reverse=True)
print("=== 大型 MoveNext 方法 ===")
for cs, rid, off, owner in cands[:15]:
    print(f"rid={rid} codesize={cs} off=0x{off:X} {owner}")

# 2) 找方法体里带 switch 指令的
print("\n=== 含 switch 指令的方法 ===")
for cs, rid, off, owner in cands:
    try:
        body = read_method_body_from_bytes(data[off:off+0x20000])
    except Exception:
        continue
    for ins in body.instructions:
        if "switch" in str(ins.opcode):
            print(f"rid={rid} codesize={cs} owner={owner} switch@IL_{ins.offset:X}")
            break
