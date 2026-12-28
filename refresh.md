# 全量更新本地切图和规范

用户提出更新时执行。当前正式源为[梨花组件库](https://www.figma.com/design/05gUNwjkjMts6RdEfBaWs8/?node-id=0-1)。普通需求只读，保留原有快照和已归档的任务。不要在 Figma 中改动源库。

## 采集

在技能和 Git 仓库外新建空工作目录，使用 `meta/` 存元数据，`png/` 存原始切图。读取官方 `figma-use` 技能，在源文件建立或沿用官方 MCP 任务会话。按 [只读采集模板](scripts/collect.js) 设置 request，实际调用 `use_figma`。请求的文件 key 和返回的文件必须一致。每个文件只存返回的 JSON 数组。分批文件采用固定宽度递增编号，避免覆盖前批。

| action | ids 来源 | 保存路径 |
|---|---|---|
| families | 组件页，空数组 | meta/families.json |
| descriptions | families 第一列的全部组 ID | meta/desc001.json 等 |
| rows | 同一批组件组 ID | meta/rows001.json 等 |
| nodes | rows 第一列的各变体 ID | meta/nodes001.json 等 |
| facts | 同一份 rows 的各变体 ID，包含没有嵌套项的变体 | meta/facts001.json 等 |
| collections | 当前文件，空数组 | meta/collections.json |
| variables | 各集合的 variableIds | meta/vars001.json 等 |
| typography、effects、paints | 每种各一次，空数组 | meta/typography.json、meta/effects.json、meta/paints.json |
| guideIds、guide | 先查指南分区，再分批读分区 ID | 只将 guide 结果保存为 meta/guide001.json 等 |

节点树和实例来源模板在接近返回上限时只输出已读的前几项。按已返回的 ID 继续剩余批次，逐一核对范围。指南页选取与当前文件相符的分区。若源库更名、更换文件或重组页面，先检查页面 ID、内部组件命名和分类，再调整映射。

对每个实际变体 ID 使用官方 `download_assets` 导出原始 PNG。下载到 `png/36-301.png` 这样的文件名，保留真实像素、透明通道和导出边缘。核对实际导出节点、文件长度、图片能否解码和可见性。不得复用旧库同编号图片。遇到源库确实无独立渲染的内部节点，复查实际节点及截图，将其 ID 映射到正确可见上层组件，存入 `meta/structure-only.json`。每次重新判断，不沿用过时例外。

## 生成和核验

在本技能根目录运行。SOURCE 为刚才的工作目录，CANDIDATE 为另一个新的空目录。构建脚本只写候选目录。

```sh
python3 -B scripts/build_snapshot.py "$SOURCE" "$CANDIDATE" --date "$(date +%F)"
python3 -B scripts/lihua_catalog.py --root "$CANDIDATE" verify
python3 -B scripts/lihua_constraints.py --root "$CANDIDATE" verify
python3 -B scripts/lihua_constraints.py compare "$CANDIDATE"
```

保留 [14 条已确认规则](constraints.md)及 [constraints.json](constraints.json)。构建会把每个变体中的实例 key、实际缩放、尺寸边界等写到 `data/component-facts.json`。按新节点树重新推导，逐个核对 `compare` 返回的新增、消失和变动项。已有语义规则不能被新样例覆盖。新组或新规格缺少依据、出现同名异库或变体与已确认规则冲突时，单列差异并保留旧版，先复核受影响规则。

将候选与实际 Figma 重新核对，比较 ID、key、变体名、逻辑尺寸、数量和变更的组件说明。若源库在导出期间变更，补查受影响的组件及样式。对比嵌套节点及文字区段，尤其是实例覆盖的按钮文案。保留隐藏层读数并标记可见性。隐藏文字框宽度可能随布局计算变化，不把它当作可见按钮的尺寸依据。单独检查导出像素与逻辑尺寸不同的项、未绑定样式和不可见项。用真实需求常用的按钮、列表和弹窗抽查外观。仅在数据齐全且复核通过后，备份旧包并整体替换 `catalog.json`、`data/`、`references/`、`tokens.md`、`typography.md`、`snapshot.json`。保留技能说明和脚本，对照新库更新使用示例与链接，重跑校验。失败时继续使用旧包。历史需求内的原始输入和授权保持原样。
