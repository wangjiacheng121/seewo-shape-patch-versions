# -*- coding: utf-8 -*-
"""解析 MoveNext 里 case 分支的关键 MemberRef/MethodDef，确认 ShapeType 常量与创建方法"""
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

DLL = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"
pe = dnfile.dnPE(DLL)
mdt = pe.net.mdtables

# 建立 MemberRef / MethodDef 名称索引
names = {}
for i, m in enumerate(mdt.MethodDef, 1):
    names[("def", i)] = str(m.Name)
for i, m in enumerate(mdt.MemberRef, 1):
    cls = str(m.Class) if hasattr(m, "Class") else "?"
    names[("ref", i)] = f"{cls}::{m.Name}"

for rid in (4394, 4395, 1732, 4404, 2603, 12, 280, 165):
    print(f"MethodDef rid={rid}: {names.get(('def',rid))}")
for rid in (153,):
    print(f"MemberRef rid={rid}: {names.get(('ref',rid))}")

# 找 ShapeType 枚举的字段 / 常量值 (查 TypeDef 里 enum 的 Literal 字段)
print("\n=== ShapeType enum 字段 ===")
for t in mdt.TypeDef:
    if str(t.TypeName) != "ShapeType":
        continue
    print("TypeDef:", str(t.TypeNamespace), str(t.TypeName))
    for f in t.FieldList:
        fr = f.row_index if hasattr(f, "row_index") else None
        if fr:
            fd = mdt.Field[fr-1]
            const = None
            for c in mdt.Constant:
                p = c.Parent
                pr = p.row_index if hasattr(p, "row_index") else None
                if pr == fr and c.Type == 8:  # int32
                    const = int.from_bytes(c.Value, "little")
            print(f"  field rid={fr} {fd.Name} = {const}")
