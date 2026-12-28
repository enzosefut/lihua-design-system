# 梨花设计系统

**技能作者　Jinglin** · [配套的梨花 UI 设计技能](https://github.com/enzosefut/Lihua-UIdesign-Skill)

在 Codex 里查询梨花 App 的组件、尺寸、文字样式和设计变量。选定组件后，可以查看对应切图，确认哪些属性固定、哪些可以随内容或容器调整。

## 安装

**只查组件规范，安装设计系统即可。** 要根据需求设计整屏并交付可编辑的 Figma 稿，请同时安装 UI 设计技能。

| 公开仓库 | 下载 | 安装文件夹名 |
| --- | --- | --- |
| [梨花设计系统](https://github.com/enzosefut/lihua-design-system) | [下载设计系统 ZIP](https://github.com/enzosefut/lihua-design-system/archive/refs/heads/main.zip) | `lihua-design-system` |
| [梨花 UI 设计](https://github.com/enzosefut/Lihua-UIdesign-Skill) | [下载 UI 设计 ZIP](https://github.com/enzosefut/Lihua-UIdesign-Skill/archive/refs/heads/main.zip) | `lihua-ui-design-precision-image` |

解压后，找到直接包含 `SKILL.md` 的文件夹，按表中名称重命名，再把整个文件夹放入 `~/.codex/skills/`。安装两个技能后，目录应当并列。

```text
~/.codex/skills/
├── lihua-design-system/SKILL.md
└── lihua-ui-design-precision-image/SKILL.md
```

设计系统已包含全量组件切图。制作整屏还需要现有 App 的页面截图，请从团队网盘同步 `APP UI图库`，把同步后的本地文件夹路径发给 Agent 即可。环境和 Figma 权限见 [UI 设计技能安装说明](https://github.com/enzosefut/Lihua-UIdesign-Skill#安装)。

## 查组件规范

可以把下面的问题直接发给 Codex。

```text
使用 $lihua-design-system，帮我查默认状态的一级大按钮。
请展示组件切图，说明宽高怎么确定，文案变长时可以调整哪些属性。
```

以 [一级大按钮](https://www.figma.com/design/05gUNwjkjMts6RdEfBaWs8/?node-id=36-301) 为例，默认变体的宽度随内容变化，**高度固定为 48 px**。当页面空间不足时，优先调整外围布局，保留按钮高度和原始缩放比例。

## 制作页面

附上需求文档和可编辑的 Figma 制作文件链接，在 Codex 中调用配套技能。

```text
使用 $lihua-ui-design-precision-image，根据附件设计跟读练习页。
请在指定的 Figma 制作文件中使用梨花组件，先给我看默认状态。
```

UI 设计技能会查询本地组件切图和 App 图库，通过 Figma MCP 核对[梨花组件库](https://www.figma.com/design/05gUNwjkjMts6RdEfBaWs8/?node-id=0-1)中的真实变体，再制作和审核页面。源组件库只读，页面保存在单独的制作文件中。

## 查阅与维护

- [组件使用指南](usage.md)介绍不同业务场景如何选型。[组件约束](constraints.md)列出 14 条已确认的规则及适用条件。
- [设计变量](tokens.md)和[文字样式](typography.md)用于核对颜色、间距和字号。
- [本地快照](snapshot.json)记录组件来源和采集日期。日常设计只读本地资料，需要更新时按[全量更新说明](refresh.md)操作。

在技能目录用 Python 3 运行以下命令，可检查本地组件资料和约束是否完整。检查不会修改 Figma，也不会同步线上变更。

```sh
python3 -B scripts/lihua_catalog.py verify
python3 -B scripts/lihua_constraints.py verify
```
