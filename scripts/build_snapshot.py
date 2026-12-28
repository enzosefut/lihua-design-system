#!/usr/bin/env python3
"""Build an offline candidate from a full MCP export, only into an empty staging directory."""

import argparse
import collections
from datetime import date as calendar
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import struct
from lihua_catalog import Catalog, require
from lihua_constraints import verify as verify_constraints

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path, help="directory containing meta/ and png/")
parser.add_argument("destination", type=Path, help="empty candidate directory outside the skill")
parser.add_argument("--date", required=True)
args = parser.parse_args()
date = calendar.fromisoformat(args.date).isoformat()
src = args.source.resolve() / "meta"
dst = args.destination.resolve()
file = "05gUNwjkjMts6RdEfBaWs8"
require(not dst.exists() or (dst.is_dir() and not any(dst.iterdir())), "请指定单独的空目录")
require(Path(__file__).resolve().parents[1] not in [dst, *dst.parents], "候选目录请放在技能之外")


def load(name):
    return json.loads((src / (name + ".json")).read_bytes())


def put(name, obj):
    p = dst / name
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )


def dg(p):
    return sha256(p.read_bytes()).hexdigest()


def url(id):
    return f"https://www.figma.com/design/{file}/?node-id=" + id.replace(":", "-")


def parts(name):
    files = sorted(src.glob(name + "*.json"))
    require(files, "缺少数据 " + name)
    return [row for path in files for row in json.loads(path.read_bytes())]


rows = parts("rows")
families = {r[0]: r[1] for r in load("families")}
desc = {id: (key, info) for id, key, info in parts("desc")}
require(len(rows) == len(set(r[0] for r in rows)) == len(set(r[2] for r in rows)), "重复的组件 ID 或 key")
require(set(families) == set(desc), "组件组与说明清单不匹配")
require(
    collections.Counter(row[5] for row in rows) == {r[0]: r[3] for r in load("families")},
    "组件组未完全导出",
)
allnodes = parts("nodes")
nodes = {n["id"]: n for n in allnodes}
require(set(nodes) == set(r[0] for r in rows) and len(nodes) == len(allnodes), "节点树未全部导出或重复")


def slots(n, path=(), visible=True):
    path = (*path, n["name"])
    visible = visible and n["visible"] and n.get("opacity", 1) > 0
    for seg in n.get("segments", []):
        yield dict(id=n["id"], path=" / ".join(path), visible=visible, **seg)
    for ch in n.get("children", []):
        yield from slots(ch, path, visible)


def write_resources():
    main = []
    internal = []
    catalog = []
    dif = []
    counts = collections.Counter()
    empty = load("structure-only") if (src / "structure-only.json").exists() else {}
    for id, name, key, w, h, fid, *extra in rows:
        family = families[fid]
        inner = family.startswith("_")
        d = "内部构件" if inner else family.split("/")[0]
        require(re.fullmatch(r"[0-9]+:[0-9]+", id) and d not in ("", ".", ".."), "组件 ID 或目录异常")
        base = {"family": family, "familyId": fid, "name": name, "id": id, "key": key, "w": w, "h": h}
        (internal if inner else main).append(base)
        n = nodes[id]
        require(
            [n[k] for k in ("id", "name", "key", "w", "h")] == [id, name, key, w, h], "节点树不匹配 " + id
        )
        stem = id.replace(":", "-")
        tree = f"data/node-{stem}.json"
        put(tree, n)
        ref = f"references/{d}/{stem}.png"
        raw = src.parent / "png" / (stem + ".png")
        require(raw.is_file() and not raw.is_symlink(), "缺少原始导出 " + id)
        out = dst / ref
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raw, out)
        size = list(struct.unpack(">II", out.read_bytes()[16:24]))
        if size != [w, h]:
            dif.append([stem, size, [w, h]])
        t = list(slots(n))
        counts.update({"slots": len(t), "visible": sum(slot["visible"] for slot in t)})
        familykey, description = desc[fid]
        catalog.append(
            dict(
                base,
                scope="内部" if inner else "主库",
                url=url(id),
                reference=ref,
                tree=tree,
                textSlots=t,
                scale=1,
                imagegenInput=ref,
                inputRole="component_appearance_only",
                sourceFileKey=file,
                familyKey=familykey,
                properties=n.get("properties", {}),
                description=n.get("description") or description,
                pngSize=size,
                sha256=dg(out),
                treeSha256=dg(dst / tree),
            )
        )
        if id in empty:
            require(size == [1, 1] and inner, "核对不可用内部构件 " + id)
            item = catalog[-1]
            item.pop("imagegenInput")
            item.update(inputRole="structure_only", parentReferenceId=empty[id])
        else:
            require(size != [1, 1], "检查空白切图 " + id)
    source_facts = parts("facts")
    facts = {r["id"]: r for r in source_facts}
    require(len(facts) == len(source_facts) and set(facts) == set(nodes), "组件覆盖记录不完整")
    put("data/component-facts.json", facts)
    put("catalog.json", catalog)
    put("data/main-inventory.json", main)
    put("data/inventory.json", internal)
    put(
        "data/families.json",
        [
            dict(
                id=fid,
                name=name,
                key=desc[fid][0],
                description=desc[fid][1],
                url=url(fid),
                scope="内部" if name.startswith("_") else "主库",
            )
            for fid, name in families.items()
        ],
    )
    put(
        "data/coverage.json",
        dict(
            reference_count=len(catalog),
            main_count=len(main),
            internal_count=len(internal),
            missing_internal=list(empty),
            missing_main=[],
            structure_only=empty,
            source_image_size_differences=dif,
            exported_text_ranges=counts["slots"],
            visible_text_ranges=counts["visible"],
            ai_input_counts={
                "component_appearance_only": len(catalog) - len(empty),
                "structure_only": len(empty),
            },
        ),
    )
    require(set(empty) <= set(nodes), "结构例外引用了未知节点")
    guide = []
    for id, title, blocks in parts("guide"):
        guide.append({"id": id, "title": title, "url": url(id), "texts": [s for _, s in blocks]})
    put("data/guide.json", guide)
    for name in ["typography", "effects", "paints", "collections"]:
        put("data/" + name + ".json", load(name))
    vs = parts("vars")
    put("data/variables.json", vs)
    require(len(vs) == len({v["id"] for v in vs}), "变量重复")
    groups = {c["id"]: c for c in load("collections")}
    table = {v["id"]: v for v in vs}

    def resolve(v, seen=()):
        if not isinstance(v, dict):
            return str(v)
        if v.get("type") == "VARIABLE_ALIAS":
            t = table[v["id"]]
            require(t["id"] not in seen, "变量循环引用")
            return resolve(t["values"][groups[t["collection"]]["defaultModeId"]], (*seen, t["id"]))
        if "opacity" in v and "color" in v:
            return resolve(v["color"], seen).split(" ·")[0] + f" · {v['opacity']:g}%"
        if "r" in v:
            return (
                "#"
                + "".join(f"{round(v[k] * 255):02X}" for k in "rgb")
                + " · "
                + f"{round(v['a'] * 100, 2):g}%"
            )
        raise ValueError(v)

    token = [
        "# 梨花设计变量",
        "",
        f"[Figma 源库]({url('0:1')}) · {date} · {len(vs)} 个变量，{len(groups)} 个集合。颜色按实际别名解析，百分比表示不透明度。浮点值保留源单位。",
        "",
        "详见[原始变量和别名](data/variables.json)、[集合与模式](data/collections.json)、[文字样式](typography.md)、[渐变](data/paints.json)和[效果](data/effects.json)。",
    ]
    for g in groups.values():
        token += ["", "## " + g["name"], "", "| 变量 | 模式 | 实际值 | 用途 |", "|---|---|---|---|"]
        for vid in g["variableIds"]:
            v = table[vid]
            for m in g["modes"]:
                item = v["values"][m["modeId"]]
                des = v["description"].replace("\n", " ").replace("|", "／")
                token.append(f"| {v['name']} | {m['name']} | {resolve(item)} | {des} |")
    (dst / "tokens.md").write_text("\n".join(token) + "\n")
    fonts = [
        "# 梨花 App 字号表",
        "",
        f"[Figma 源库]({url('0:1')}) · {date}。使用组件文字槽的 textStyleId 与[源样式](data/typography.json)对照，跨文件按样式 key 核对。文字槽未绑定时记录实际字号、行高和字重，保留未核实标记。",
        "",
        "| 文字样式 | 字号 | 行高 | 字体 | 字重 |",
        "|---|---:|---:|---|---|",
    ]
    for s in load("typography"):
        fonts.append(
            f"| {s['name']} | {s['size']} | {s['line']['value']} | {s['font']['family']} | {s['font']['style']} |"
        )
    (dst / "typography.md").write_text("\n".join(fonts) + "\n")
    fixed = ["catalog.json", "tokens.md", "typography.md"] + [
        "data/" + n.name for n in sorted((dst / "data").glob("*.json")) if not n.name.startswith("node-")
    ]
    put(
        "snapshot.json",
        dict(
            schema=1,
            file_key=file,
            library="梨花组件库",
            page_id="0:1",
            guide_page_id="867:920",
            snapshot_date=date,
            source_url=url("0:1"),
            component_count=len(catalog),
            family_count=len(families),
            collection_count=len(groups),
            hashes={name: dg(dst / name) for name in fixed},
        ),
    )


if __name__ == "__main__":
    write_resources()
    current = Catalog(dst)
    print(json.dumps({**current.verify(), "constraints": verify_constraints(current)}, ensure_ascii=False, indent=2))
