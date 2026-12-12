# -*- coding: utf-8 -*-
"""
分析下一个可用代码洞穴(cave): 利用 PE 文件末尾的对齐填充区存放新增 IL,
再通过修改 codesize + 跳转表把 case 0 (Drawing=直线) 导向新代码。

但更简洁的方案: 在方法体内已有 4 个 CreateShapeElement 调用分支,
其中 case 6 (RightTriangle=6) 实际指向 Triangle 分支(传12).
我们可以把 case 0 重定向到 Triangle 分支, 并把 Triangle 分支的
点数检查从 ==3 改为 ==2, 同时 ShapeType 从 12 改为 1(Line)。

但这样会破坏真三角形(case 3,4,5)的点数检查...

最终方案: 复用 case 6 的分支! 因为 WinRT 枚举 6=RightTriangle,
如果直线被识别为 RightTriangle 的概率存在但不精确。

真正稳妥: 直接改 switch case 0 -> 指向 IL_02DF (Rectangle 分支),
并在 IL_02DF 分支前插入点集直线判定。这需要在 case0 专属代码区写入.

经核查: 0x3B01A 之后是 switch 跳转表本身(15*4=60字节, 0x3B01D-0x3B058),
之后紧跟 IL_0291. 无法直接插入.

=> 采用【代码洞方案】: PE 末尾通常有大量 0 填充, 可容纳 ~30 字节新 IL,
   通过把 case 0 的目标设为新代码 IL offset (codesize 之外) 来跳转。
   但 CLR 要求 IL offset < codesize, 所以必须同时扩大 codesize 并把
   新代码放在原 codesize 之后、EH 表之前——但 EH 表紧跟代码区, 无空间。

=> 最终采用【替换现有不常用分支】:
   观察 switch case 8 = Rectangle(枚举值8), 分支 IL_02DF 检查 Count==4,
   传 ShapeType=5。直线场景 Count 通常为 2, 不会命中——该分支对直线无效。
   
   而 case 3/4/5/6 都指向 IL_0293 (Triangle, Count==3, ShapeType=12)。
   
   直线识别不出来时 -> Drawing(0) -> case 0 -> IL_0312 (leave, 无处理)。
   
   所以: 把 case 0 目标 = IL_0293 (Triangle分支), 并把 Triangle分支的
   ShapeType 12 -> 1 (Line), Count检查 3 -> 2。
   同时原 Triangle 用例(case 3/4/5/6)也走这分支会被破坏，但:
   - 形状识别笔主要用途是画圆/矩形/三角形标准化, 破坏三角形不可接受。
   
=> 采用【扩展EH间隙】: 检查 EH 表结构, 看是否有可移动空间。
   实际上 .NET 方法体布局: header | IL code | EH clauses | (padding)
   下一个方法从 0x3ADD8 对齐位置开始. 我们可以在 EH 表后、下一方法前
   放置新 IL, 并把 codesize 扩大覆盖它, 同时保持 EH 表位置不变 —— 但
   codesize 扩大会让 CLR 把 EH 表当 IL 解析, 不可行。

结论: 最稳妥是【修改目标分支的 ShapeType 参数 + 让 case0 与图形分支分离】
      借助一个未使用的 ShapeType 值做"标记", 通过重写 CreateShapeElement
      本地函数, 使其根据 pointList.Count==2 自动用 Line。

让我重新审视 CreateShapeElement (rid=4394) 的 IL —— 如果我在它开头
插入判断: 若 points.Count==2 则 shapeType=1, 否则用传入值。
这是一个"通用增强", 对所有形状分支生效, 且直线(2点)会自动变 Line!
但直线走 case 0 (leave) 根本不调用 CreateShapeElement...

所以前置条件: case 0 (Drawing) 必须被导向某个 CreateShapeElement 调用。
case 0 当前 -> IL_0312 (leave.s 852)。istance 852是异常处理结束.
改为 -> IL_02DF (Rectangle分支, Count==4 检查) - 直线2点通不过.
改为 -> IL_0293 (Triangle分支, Count==3 检查) - 直线2点通不过.
改为 -> IL_02F8 (Polygon分支, Count>=4 检查) - 通不过.

=> 所有现有分支都有点数检查, 直线2点都无法通过!

唯一出路: 把 case 0 导向某个分支的【跳过检查部分】, 即:
   IL_02A2 (ldloc local8; ldc.i4.s 12; call CreateShapeElement; br)
   或 IL_02D4 (ldloc local8; ldc.i4.s 14; call...)
   或 IL_02D4/02EE/0307 等"传参+调用"片段

比如 case 0 -> IL_02A2: 会执行 ldc.i4.s 12 (Triangle) + CreateShapeElement
                            然后 br 788 (跳到方法末尾)
   但此时 pointList 来自 Drawing 识别结果（可能有很多点），会用所有点创建三角形 —— 形状不对但不是直线。

再把 IL_02A4 的 `ldc.i4.s 12` 改为 `ldc.i4.1` (Line):
   但这会影响 case 3/4/5/6 的真三角形分支(它们也走 IL_0293->02A2)。

除非: 把 case 3/4/5/6 重定向到另一个分支! 比如都指向 IL_02C5 (Rhomboid分支, Count==4, 传14)。
   三角形3点通不过 Count==4 -> 破坏三角形。

或者: 把 case 3/4/5/6 重定向到 case 8 的分支 IL_02DF (Rectangle, Count==4) - 也不行。

真正的解: 【复制一份"传参+调用"代码到别处】, 利用其他方法的代码洞或 PE 尾部。
"""
print("分析结论见文件注释")
