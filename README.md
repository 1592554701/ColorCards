# Color Cards · Blender 色卡标注

![Version](https://img.shields.io/badge/version-v1.0.0-blue)
![Blender](https://img.shields.io/badge/Blender-5.3%2B-orange)

面向 Blender 3D 视图的色卡标注与出图工具。支持连续拖拽标注、千通彩立邦梦幻 1988 色中英文检索与匹配、5 套预设样式、智能避让排版，以及透明 PNG / 矢量 SVG / 矢量 PDF / 合成成图与 Excel 色卡表一键导出。

> **1.0.0 正式版亮点**：已直接内置 **千通彩立邦梦幻 1988 色 + 14 套 PANTONE 色库（22,343 色）**，开箱即用；引线与文字已移除暗色描边；安装包已随附 ReportLab 与 XlsxWriter 依赖。

---

## 功能展示

### 1. 视口连续拖拽标注
![视口连续标注与侧边栏](docs/images/01-viewport-labeling.png)

### 2. 多预设样式与纯净引线
![五套标注样式预设与端点样式](docs/images/02-presets-and-styles.png)

### 3. 一键多格式导出工作流
![多格式导出与 Excel 色卡表](docs/images/03-export-workflow.png)

---

## 功能亮点

- **视口连续拖拽标注**：在 3D 视图顶部点击铅笔图标启用连续标注，按住左键从模型表面拖出松开即可完成；旁边的眼睛图标可一键显隐视口标注（不影响各条标注可见性与导出）。
- **无暗色描边纯净渲染**：3D 视口、SVG、PDF、PNG 四个输出通道的引线与文字均不添加暗色描边，画面更清爽。
- **内置色库与色差匹配**：
  - 内置千通彩立邦梦幻 1988 色（中英文双语，支持按中文名、英文译名、色号、HEX 或 R,G,B 搜索）。
  - 使用 sRGB → Lab D65 计算 CIEDE2000 色差排序，非完全匹配自动标注 `≈`。
  - 内置 **14 套 PANTONE 色库**（`C` / `U` / `CP` / `UP` / `PC` / `PU` / `PN C` / `PN U` / `TCX` / `TPG` / `TSX` / `TN` / `TPM` / `MG C`，共 22,343 色），开箱即用，无需额外安装其他插件。
- **5 套标注预设与独立排版**：
  - 提供极简、设计、施工、国际、技术 5 套预设（国际预设自动切换英文）。
  - 支持自定义边框、圆角、色块尺寸、内边距、行距、端点样式（圆点 / 圆环 / 箭头）和背景透明度。
  - 支持智能方向避让、安全边距百分比限制、按相机独立保存布局与可见性。
- **一键多格式导出**：
  - 支持 **透明 PNG**、**矢量 SVG**、**矢量 PDF**、**一键合成成图** 以及 **Excel 色卡表**（含色样、品牌色库、色号、名称、页码、HEX 与材质）。
  - 随包附带 ReportLab 与 XlsxWriter，无需额外安装第三方依赖。
- **交互、跟踪与备份**：
  - Alt + 左键拖动标签、端点或自由折点；支持双击编辑、Shift 多选与批量移动/显隐/锁定。
  - 默认跟踪材质表面颜色变化，展开面板时检查并提示同步。
  - 默认开启本机自动备份（保留最近 20 份），支持 JSON 恢复；快捷键可自定义并检查键位冲突。

---

## 安装方法

1. 前往 [Releases](https://github.com/1592554701/ColorCards/releases/latest) 下载 **`ColorCards-1.0.0.zip`**。
2. 打开 Blender，进入 **编辑 → 偏好设置 → 插件 → 从磁盘安装**，直接选择下载的 `.zip` 文件（无需解压）。
3. 勾选启用 **Color Cards**。
4. 在 **3D 视图 / 着色器编辑器** 按 `N` 打开侧边栏，切换到 **色卡 / Color Cards** 页签即可使用。

> 适用版本：Blender 5.3+（Windows）。导出 PNG 与成图明暗参考需 Blender Python 环境支持 Pillow；查看 SVG 需系统安装对应字体（默认使用微软雅黑）。

---

## 快速使用

1. **添加标注**：点击顶部铅笔开关或侧边栏「添加标注」，按住左键从模型表面拖出至合适位置松开完成；按 `Esc` 或右键退出连续模式。
2. **调整位置**：`Alt + 左键` 拖动标签主体、端点或自由折点；按住 `Ctrl` 可暂停吸附。
3. **预设与语言**：在「标注内容与预设」中切换预设或中英文标注语言；在「智能排版与安全边距」中调整自适应尺寸与边距。
4. **导出成图**：在「出图与自动导出」中按需勾选 PNG、SVG、PDF、合成图，或在渲染完成后自动输出（默认关闭）。
5. **批量编号与色卡表**：填写编号前缀（如 `墙面-`）后点击自动编号，可一键导出带色样的 Excel 色卡表。

---

## Quick Start (English)

1. Download **`ColorCards-1.0.0.zip`** from [Releases](https://github.com/1592554701/ColorCards/releases/latest).
2. In Blender, go to **Edit → Preferences → Add-ons → Install from Disk** and select the `.zip` archive directly.
3. Enable **Color Cards**, press `N` in the 3D Viewport, and open the **Color Cards** sidebar tab.
4. Click the pencil icon in the header for continuous labeling: drag from a mesh surface and release. Use the eye icon to toggle viewport visibility.
5. Expand **Label content**, **Layout**, or **Render & export** to switch presets, adjust margins, and export Transparent PNG, Vector SVG, Vector PDF, Composite PNG, or Excel schedules.

---

## 说明与致谢

- 内置立邦色库中文名称与模拟色值整理自千通彩（`https://www.qtccolor.com/secaiku/dir/28`），英文译名根据中文名整理，并非立邦官方英文商品名。屏幕模拟色仅供选色与排版预览，生产打样请以对应版本的实物色卡为准。
- 随发布包附带的第三方开源组件：[ReportLab](https://www.reportlab.com/)（PDF 导出）与 [XlsxWriter](https://xlsxwriter.readthedocs.io/)（Excel 色卡表导出），许可证文件位于安装包内对应目录。
