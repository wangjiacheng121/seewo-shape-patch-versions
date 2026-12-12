# 版本总表：希沃形状识别「直线标准化」补丁

本仓库按时间顺序归档了从轻白板到白板 5 的全部补丁版本。**当前部署版本为 v6**（v7 已完成但因 PE 结构问题回滚，保留作技术存档）。

> 目标程序：希沃白板 5 `EasiNote5 5.2.4.11451` / 希沃轻白板 `EasiNote5C 1.0.1.9830`
> 补丁对象：`Cvte.Paint.Shell.dll` 中的 `FastCreateShapeInkRecognizerMode.Recognize` 状态机。

## 一、版本一览

| 版本 | 目标 | 产物文件 | SHA256(前16) | 判据 / 做法 | 结果与状态 |
| --- | --- | --- | --- | --- | --- |
| 轻白板 v1 | EasiNote5C | `Cvte.Paint.Shell.dll.patched` | `1d75b6c8cf7ca07c` | Drawing(0) 分支：raw.Count≥2 即用原始笔迹点建线，包围矩形取首尾点 | 早期版本，直线曾变成水平定长；保留存档 |
| 白板5 v1 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.patched` | `49eaa8e2b53719d8` | Drawing(0) 且 pointList.Count≤6 → 用 raw 建线 | 能识别直线；大曲率曲线停留久被误判为直线 |
| v2 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v2.patched` | `8052160a7e93624c` | 几何曲率判定（叉积/弦长），扩建 `.text` 并后移 `.rsrc/.reloc` | **失败**：节从前往后移动导致 `.rsrc` 覆盖 `.reloc`，`BadImageFormatException` 闪退 |
| v3 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v3.patched` | `45456f7f4aa13f43` | 同 v2 几何判定，修正为从后向前移节；劫持 `SetStateMachine` 作 helper | **失败**：helper 被 async builder 误调用且漏设 boundingRect，识别后轨迹消失 |
| v4 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v4.patched` | `a3d6420fe849bb7b` | 回到等长 IL：raw.Count≤8 且 pointList.Count≤6（组合判定） | 启动正常；但 raw 含停顿点，raw.Count≤8 几乎不成立 → 直线无法标准化 |
| v5 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v5.patched` | `e111187ea2587c42` | 去掉 raw≤8，仅用 pointList.Count≤3 | 直线可标准化；但 3 点的弯曲轨迹也被标准化、原笔迹被舍去 |
| **v6（当前）** | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v6.patched` | `ffed55ebca085b61` | 收紧为 pointList.Count==2；≥3 点走回原分支保留手绘 | **当前部署**：大曲率轨迹完整保留；代价是部分被 WinRT 输出为 3 点的直线不标准化 |
| v7 | EasiNote5 | `Cvte.Paint.Shell.dll.en5.v7.patched` | `49b86a520c65d8db` | 几何共线判定：把 `CreateShapeElement` 搬到 PE 扩展区，入口按 shapeType==Line 做叉积判定 | **已回滚**：首版因 `SHIFT=0x1000` 使 `.text` 与 `.rsrc` 虚拟区重叠 → `BadImageFormatException`；改 `SHIFT=0x400` 后可正常启动，但用户选择回滚到 v6 |

## 二、技术脉络

核心矛盾：**WinRT 对直线和“停留后被简化的曲线”都可能输出 3 个点**，单纯用 `pointList.Count` 无法可靠区分——这正是 v5/v6 反复横跳的原因。

- **v1**：只判 `pointList.Count`（≤6）→ 曲线误判。
- **v2/v3**：引入几何共线判定（叉积 vs 弦长平方），思路正确但实现踩了 PE 与 async 状态机的坑。
- **v4**：误以为原始笔迹点数少即直线，忽视了停顿期间仍在持续采样（`raw.Count` 通常 30~90），判据失效。
- **v5/v6**：在点数阈值上反复调整，各有取舍。
- **v7**：换到 `CreateShapeElement` 入口做几何判定（避开 async 状态机），因 PE 节布局问题最终未采用。

### 关键 IL / PE 知识点

- 等长替换区：`MoveNext` 中 `IL_01F4~IL_024D`（0x5A 字节，原为日志代码），等长替换不改方法体长度、不碰 switch 表。
- token：`0x040006B3` 指向完整原始笔迹列表（含停顿点）；`0x040006C4` 为 `pointList`；`0x0600112A` 为 `CreateShapeElement`。
- `InkAnalysisDrawingKind.Drawing = 0`（直线归入此类，WinRT 没有独立的 Line 枚举）。
- 三角形等分支字节在所有等长 IL 版本中都未改动，因此识别三角形/矩形/圆/多边形始终正常。
- 几何判定内联需要 174 字节，塞不进 90 字节等长区——这是 v7 不得不做 PE 扩展的原因。
- PE 扩展时 `SHIFT` 必须 ≤ `0x400`：更大的值会让 `.text` 虚拟区末端越过 `.rsrc` 起始 RVA，触发 `BadImageFormatException`。

## 三、目录说明

| 目录 | 内容 |
| --- | --- |
| `generators/` | 各版本补丁生成脚本（含完整注释与版本背景） |
| `builds/` | 各版本已生成的补丁 DLL（标注见上表哈希） |
| `analysis/` | 逆向分析、反汇编、IL 与 PE 验证脚本 |
| `deploy/` | 补丁部署 / 回滚脚本（轻白板 `deploy.py`、白板5 `deploy_en5.py`） |
| `backups/` | 两份原版 DLL（用于重建补丁与回滚校验） |
| `prepare.py` | 把归档还原成脚本可直接运行的 `workspace/` 布局 |

## 四、重建方法

```bat
python prepare.py
cd workspace
python -S make_patch_en5_v6.py
REM 生成的补丁 DLL 在 workspace 根目录，按需拷回 builds/
```

各生成脚本从同目录 `backup/` 读取原版 DLL，因此需先运行 `prepare.py`。

## 五、当前部署状态（截至归档时）

- 白板 5：部署 **v6**，默认开启形状识别。
- 轻白板：原版 DLL + 原版配置（默认关闭形状识别）。
- v7 及更旧的失败版本仅作存档，未部署。
