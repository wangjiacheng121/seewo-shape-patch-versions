# 希沃白板 · 形状识别补丁版本归档

希沃白板 5 / 轻白板「形状识别笔 · 直线标准化」补丁的**完整版本归档**：逐版保留生成脚本、补丁产物、分析工具与部署脚本，并详细记录每个版本的设计、哈希、成败原因。

> **当前部署版本：v6**。版本演进与技术细节见 **[VERSIONS.md](VERSIONS.md)**。

## 这个仓库做什么

- 通过 patch `Cvte.Paint.Shell.dll` 的 `FastCreateShapeInkRecognizerMode.Recognize`，让手绘直线被识别并标准化为规则直线；
- 三角形/矩形/圆/多边形等**原生识别完全保留**（这些 switch 分支字节从未改动）；
- 记录从 v1 到 v7 的完整试错过程，含失败版本的崩溃根因，便于复盘与继续开发。

## 三个仓库的分工

| 仓库 | 职责 |
| --- | --- |
| `seewo-camera-quick-button` | 轻白板展台快捷按键（独立悬浮窗，含一键自启动部署） |
| `seewo-shape-config` | 只改配置、默认开启形状识别（不碰 DLL，可恢复默认） |
| **本仓库** `seewo-shape-patch-versions` | 形状识别 DLL 补丁的各版本源码与产物 |

## 目录

```
.
├── VERSIONS.md        # ★ 版本总表：每版判据、哈希、结果、失败原因
├── prepare.py         # 归档 -> 可运行 workspace 布局
├── generators/        # 各版本补丁生成脚本（make_patch*.py）
├── builds/            # 各版本补丁 DLL
├── analysis/          # 反汇编 / IL / PE 分析验证脚本
├── deploy/            # 部署与回滚脚本
│   ├── deploy.py / deploy.cmd       # 轻白板（原版状态）
│   └── deploy_en5.py                # 白板5（部署补丁 + 默认开启）
└── backups/           # 两份原版 DLL（重建/回滚校验用）
```

## 快速开始

```bat
REM 1. 还原出可运行的目录布局
python prepare.py

REM 2. 进入 workspace（所有脚本已平铺，开箱即用）
cd workspace

REM 3. 重新生成某个版本
python -S make_patch_en5_v6.py

REM 4. 部署（需先关闭对应希沃软件，且以管理员权限运行）
python -S deploy_en5.py apply
```

回滚：

```bat
cd workspace && python -S deploy_en5.py revert
```

> 工具链：生成脚本用 **Python 3** 即可（不依赖第三方库）；分析脚本需要 `dnfile` + `dncil`（`pip install dnfile dncil`）。

## 版本速览

| 版本 | 一句话 | 状态 |
| --- | --- | --- |
| 轻白板 v1 / 白板5 v1 | 点数阈值判直线 | 存档 |
| v2 / v3 | 几何曲率判定（PE 扩展） | 失败存档（闪退 / 轨迹消失） |
| v4 | 原始点数 ≤8 组合判定 | 存档（判据失效） |
| v5 | pointList≤3 | 存档（曲线误判） |
| **v6** | pointList==2 | **当前部署** |
| v7 | CreateShapeElement 入口几何判定 | 回滚存档（PE 节问题） |

完整说明见 [VERSIONS.md](VERSIONS.md)。

## 许可与声明

- 补丁对象 `Cvte.Paint.Shell.dll` 及希沃系列软件版权归**希沃（Seewo）**所有；本项目仅作个人学习与逆向研究记录。
- `backups/` 中的原版 DLL 与 `builds/` 中的补丁 DLL 来自本机希沃安装目录，**分发前请自行确认符合相关软件许可与当地法律**；如用于公开仓库，建议仅保留脚本、由使用者自行从本机提取原版 DLL。
- 配置文件 `Configs.fkv` 可能含登录 token 等个人信息，**本仓库不包含任何配置文件副本**；如需回滚基准，请在部署前自行备份本机配置。

## 配套

默认开启形状识别但不替换 DLL 的轻量方案见 `seewo-shape-config` 仓库。
