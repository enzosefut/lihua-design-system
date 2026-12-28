// Read-only Figma MCP helper for an explicitly requested library refresh.
// Choose action and node IDs from earlier inventory results. Never mutate the file.
const request = {file_key:"05gUNwjkjMts6RdEfBaWs8",action:"families",ids:[]}
if (!figma.fileKey || figma.fileKey!==request.file_key) throw Error("Confirm library identity")
const action=request.action, ids=request.ids
const page=await figma.getNodeByIdAsync((action==="guide"||action==="guideIds")?"867:920":"0:1")
if(page?.type!=="PAGE")throw Error("Check page IDs")
await figma.setCurrentPageAsync(page)
figma.skipInvisibleInstanceChildren=false
if(action==="families"){
  const entries=page.findAllWithCriteria({types:["COMPONENT","COMPONENT_SET"]})
  return entries.filter(n=>n.type==="COMPONENT_SET"||n.parent?.type!=="COMPONENT_SET")
    .map(n=>[n.id,n.name,n.type,n.type==="COMPONENT_SET"?n.children.length:1])
}
if(action==="guideIds") {
  const g=await figma.getNodeByIdAsync("867:920")
  if(g?.type!=="PAGE")throw Error("Check guide")
  return g.children.filter(n=>n.type==="FRAME").map(n=>[n.id,n.name])
}
if(action==="collections") {
  const groups=await figma.variables.getLocalVariableCollectionsAsync()
  return groups.map(c=>({id:c.id,key:c.key,name:c.name,modes:c.modes,defaultModeId:c.defaultModeId,variableIds:c.variableIds}))
}
if(action==="variables"){
  const variables=await Promise.all(ids.map(id=>figma.variables.getVariableByIdAsync(id)))
  return variables.map(v=>{
    if(!v)throw Error("Missing variable")
    return {id:v.id,key:v.key,name:v.name,type:v.resolvedType,collection:v.variableCollectionId,values:v.valuesByMode,description:v.description,scopes:v.scopes}
  })
}
if(action==="typography"||action==="effects"||action==="paints"){
  const styles=action==="typography"?await figma.getLocalTextStylesAsync():
    action==="effects"?await figma.getLocalEffectStylesAsync():await figma.getLocalPaintStylesAsync()
  return styles.map(s=>{
    const base={id:s.id,key:s.key,name:s.name,description:s.description,bindings:s.boundVariables||{}}
    if(s.type==="TEXT")return {...base,font:s.fontName,size:s.fontSize,line:s.lineHeight,spacing:s.letterSpacing}
    return {...base,value:s.type==="EFFECT"?s.effects:s.paints}
  })
}
if(!ids.length)throw Error("Use explicit IDs from the source inventory")
const group=await Promise.all(ids.map(id=>figma.getNodeByIdAsync(id)))
for(const n of group){
  if(!n)throw Error("Missing node")
  let p=n.parent
  while(p&&p.type!=="PAGE")p=p.parent
  if(p?.id!==page.id)throw Error("Unexpected source page")
}
if(action==="guide")return group.map(n=>{
  if(n.type!=="FRAME")throw Error("Not a guide frame")
  return [n.id,n.name,n.findAllWithCriteria({types:["TEXT"]}).filter(t=>t.visible).map(t=>[t.name,t.characters])]
})
if(action==="descriptions")return group.map(n=>{
  if(!["COMPONENT_SET","COMPONENT"].includes(n.type))throw Error("Unexpected family")
  return [n.id,n.key,n.description||""]
})
if(action==="rows"){
  const rows=[]
  for(const f of group){
    const list=f.type==="COMPONENT_SET"?f.children:[f]
    for(const n of list)if(n.type==="COMPONENT")rows.push([n.id,n.name,n.key,n.width,n.height,f.id])
  }
  return rows
}
// The main key and the actual scale on each nested instance identify overrides.
// A layer name alone cannot distinguish two variants from different libraries.
if(action==="facts") {
  const result=[]
  let used=0
  for(const n of group) {
    if(n.type!=="COMPONENT"||n.remote)throw Error("Check variant ID")
    const instances={}
    for(const child of n.findAllWithCriteria({types:["INSTANCE"]})) {
      const source=await child.getMainComponentAsync()
      if(!source?.key)throw Error("Missing nested component on "+child.id)
      instances[child.id]=[source.key,child.scaleFactor]
    }
    const data={id:n.id,key:n.key,instances}
    if(n.cornerRadius===figma.mixed)
      data.corners=[n.topLeftRadius,n.topRightRadius,n.bottomRightRadius,n.bottomLeftRadius]
    if(n.strokes.length&&n.strokeWeight!==figma.mixed)data.strokeWeight=n.strokeWeight
    for(const field of ["minWidth","maxWidth","minHeight","maxHeight"])
      if(n[field]!=null)data[field]=n[field]
    const bytes=JSON.stringify(data).length+1
    if(used+bytes>38000){
      if(!result.length)throw Error("Collect this variant separately")
      break
    }
    result.push(data)
    used+=bytes
  }
  return result
}
if(action!=="nodes")throw Error("Unknown action")
function tree(n){
  const t={id:n.id,name:n.name,type:n.type,x:n.x,y:n.y,w:n.width,h:n.height,visible:n.visible}
  if("cornerRadius" in n&&n.cornerRadius!==figma.mixed)t.r=n.cornerRadius
  if("layoutMode" in n){
    t.layout=n.layoutMode
    t.gap=n.itemSpacing
    if(n.layoutMode!=="NONE")t.pad=[n.paddingTop,n.paddingRight,n.paddingBottom,n.paddingLeft]
  }
  if("layoutSizingHorizontal" in n)t.sizing=[n.layoutSizingHorizontal,n.layoutSizingVertical]
  if(n.opacity!==1)t.opacity=n.opacity
  t.bound=n.boundVariables||{}
  if(Object.keys(n.explicitVariableModes||{}).length)t.modes=n.explicitVariableModes
  if(n.type==="TEXT"){
    t.segments=n.getStyledTextSegments(["fontName","fontSize","lineHeight","letterSpacing","textStyleId","boundVariables"])
    t.align=n.textAlignHorizontal
  }
  if(n.type==="COMPONENT"){
    t.key=n.key
    t.properties=n.variantProperties||{}
    if(n.description)t.description=n.description
  }
  if("children" in n)t.children=n.children.map(tree)
  return t
}
const result=[]
let size=0
for(const n of group){
  if(n.type!=="COMPONENT")throw Error("Check variant ID")
  const row=tree(n)
  const bytes=encodeURIComponent(JSON.stringify(row)).replace(/%[A-F0-9]{2}/gi,"a").length
  if(size+bytes>41000){
    if(!result.length)throw Error("Single component exceeds response limit")
    break
  }
  result.push(row)
  size+=bytes+1
}
return result
