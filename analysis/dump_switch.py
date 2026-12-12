# -*- coding: utf-8 -*-
import dnfile, struct
from dncil.cil.body.reader import read_method_body_from_bytes

DLL = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"
pe = dnfile.dnPE(DLL)
data = pe.__data__
off = 0x3ADC8  # rid=4400 MoveNext
body = read_method_body_from_bytes(data[off:off+0x2000])

# 找到 switch 指令的文件偏移
ins_list = list(body.instructions)
sw = None
for x in ins_list:
    if "switch" in str(x.opcode):
        sw = x
        break
sw_off = off + sw.offset + 1  # 跳过 0x45 opcode
n = struct.unpack_from("<I", data, sw_off)[0]
print(f"switch @ file 0x{sw_off:X}, IL_{sw.offset:X}, count={n}")
targets = []
for i in range(n):
    rel = struct.unpack_from("<i", data, sw_off + 4 + i*4)[0]
    targets.append(sw.offset + 5 + 4*n + rel)
for i, t in enumerate(targets):
    print(f"  case {i}: IL_{t:04X}")

# dump IL_01F0 到 IL_0400 区间的指令(覆盖 switch 及所有 case)
print("\n=== IL 指令 (0x1E0 - 0x400) ===")
for x in ins_list:
    if not (0x1E0 <= x.offset <= 0x400):
        continue
    op = str(x.opcode)
    operand = x.operand
    extra = ""
    if hasattr(operand, "rid"):
        extra = f"rid={operand.rid}"
    elif isinstance(operand, (list, tuple)):
        extra = "[" + ", ".join(str(v.value if hasattr(v,'value') else v) for v in operand[:6]) + "]"
    elif operand is not None:
        extra = str(operand)
    print(f"  IL_{x.offset:04X} (file {off+x.offset:06X}): {op:14s} {extra}")

# 翻查 InkAnalysisDrawingKind 枚举的元数据（若存在）
print("\n=== 搜索 InkAnalysisDrawingKind 相关 MemberRef/TypeRef ===")
for t in pe.net.mdtables.TypeRef:
    if "InkAnalysisDrawingKind" in str(t.TypeName):
        print("TypeRef:", str(t.TypeNamespace), str(t.TypeName))
