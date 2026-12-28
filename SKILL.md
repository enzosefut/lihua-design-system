---
name: lihua-design-system
metadata:
  author: "Jinglin"
description: 为梨花 App 设计提供指定 Figma 源库的组件变体、全量本地 PNG 切图、使用指南、文字样式、设计变量与节点属性。配合梨花 UI 技能进行 ImageGen 参考选择、可编辑 Figma 实例制作和规范复核。只有用户要求更新时才同步本地快照。
---

# 梨花设计系统

使用用户指定的[梨花组件库](https://www.figma.com/design/05gUNwjkjMts6RdEfBaWs8/?node-id=0-1)和[组件库使用指南](https://www.figma.com/design/05gUNwjkjMts6RdEfBaWs8/?node-id=867-920)。文件 key 为 `05gUNwjkjMts6RdEfBaWs8`。同名的 Community、ver1、回忆录等库不可混用。文件 key、已发布库的 library key、组件组 key 和实际变体 key 分别核对。

组件切图全量保存在本地，由用户定期发起更新。正常设计任务只读本目录。V1.1 正式轮次继续实时查询 Figma 组件属性及 App 图库，默认向 ImageGen 提供本地选中切图。独立查规范可直接查本地资料。源库快照日期与资源摘要见 [snapshot.json](snapshot.json)。

## 先查可调范围

从[已确认的 14 条规则](constraints.md)和[组件组策略](constraints.json)读取设计意图。按变体取实际数值，结合 [Figma 嵌套实例记录](data/component-facts.json)和节点树判断父组件已有覆盖。用下面的命令核对组件、保护字段、文字样式、绑定和使用条件。数值以逻辑像素为准。可伸缩轴的示例尺寸只作参考。

```sh
python3 -B scripts/lihua_constraints.py show 36:301 110:480
python3 -B scripts/lihua_constraints.py verify
```

[约束推导脚本](scripts/lihua_constraints.py)区分固定尺寸、内容撑开、容器分配、比例和有条件的调整。未明确的语义或视觉结果交主代理核实。普通制作只取本轮选件。V1.1 在[制作前和回读后](../lihua-ui-design-precision-image/references/component-constraints.md)核对同一份规则。不要根据截图估算尺寸，也不要在处理需求时改写规则。

## 选择组件

从本技能目录执行下面的只读命令。多个条件同时满足才返回。按需缩小关键词或查准确节点。

```sh
python3 -B scripts/lihua_catalog.py find 'Button 按钮' 'size=large' 'style=level 1,' 'state=default'
python3 -B scripts/lihua_catalog.py find '110:480'
python3 -B scripts/lihua_catalog.py verify
```

1. 先明确页面、用户动作、组件层级、状态与允许改动的区域。按场景读[使用规则](usage.md)、[组件描述](data/families.json)及[官方指南文字](data/guide.json)。指南中的示例文案只用来判断用途。
2. 在 [catalog.json](catalog.json) 中按 `family`、`name`、`id` 查询，核对 `familyId`、`familyKey`、`key`、`properties`。优先选主库组件，内部构件用于追溯嵌套。使用 `tree` 查看子层位置、显示状态、内边距、自动布局、文字区段和变量别名。读取 `textSlots`，参考当前变体中 `visible: true` 的文字。`visible: false` 的隐藏文案只供追溯，隐藏文字框的宽度可能随自动布局变化。按 `textStyleId` 查[原始文字样式](data/typography.json)。项目最小字号沿用 14 pt，发现冲突时标明具体槽位及适配影响。
3. 按 `imagegenInput` 打开实际 PNG。相对路径从本目录解析。逻辑尺寸用 `w`、`h`，原图像素用 `pngSize`。保留投影、外扩边缘及自动布局计算的小数。只选本屏实际需要的图片，不能将其他状态当作当前状态。内部平铺图文网格没有独立可见内容时，用 `parentReferenceId` 查上层变体并以该变体的真实 ID 另行选用。
4. 对接 [V1.1 的当轮查询](../lihua-ui-design-precision-image/references/figma-lookup.md) 时，从同一源库读回真实变体、使用说明、文字槽与绑定。逐项核对文件、节点、组件 key、组件组、名称、状态和逻辑尺寸。通过后把本地 PNG 原样归档到本轮，作为 ImageGen 的真实图片输入并说明用途。未查到、错库、尺寸变化、图片过时或无可见内容时，不得把旧图片当成最新规范。先查可用的真实上层组件；确需新来源时可单独导出本轮有效参考，记录实际调用，不写回共享切图库。
5. 依据[变量表](tokens.md)、[字号表](typography.md)和本轮实际来源制作可编辑稿。用真实变体 key 和实例属性核实来源。允许拼接、文案替换和容器宽度适配，遵守明确的尺寸、样式和状态要求。大、中、小按钮高度分别保持 48、40、32 px，按钮实例缩放为 1。空间不足优先调整外围布局。禁止为通过检查改动共享母版、改小字号、解除实例绑定或把整页图当成结构层。
6. 按[节点与组件检查](../lihua-ui-design-precision-image/references/figma-audit.md)回读最终画板，核对实际状态、嵌套实例、可见文字、尺寸、样式及变量，不能从栅格图断言已绑定。无法核实的字段单列。最后用同一手机宽度查看真实 App 页面、组件参考、ImageGen 原稿与正式导出，按本轮改动和保护项逐一审查。

## 维护与来源

[主库清单](data/main-inventory.json)和[内部构件清单](data/inventory.json)列出实际节点，[导出记录](data/coverage.json)区分原始 PNG 和可用参考。资源校验只能确认本地的一致性。即使组件 key、名称和尺寸未变，线上颜色等细节仍可能有变化。当前轮次结合源库属性与实图判断差异。

用户明确要求同步时按[全量更新说明](refresh.md)操作。不要在普通设计任务中自动下载全库、改写切图或设置定时任务。
