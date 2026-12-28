#!/usr/bin/env python3
"""Derive the Lihua constraint set from a verified catalog and this round's MCP observations.

The installed code and approved rules are trusted separately from --root (data).
The output contains plain values only. Rechecking a past run needs no catalog.
"""

import argparse
import json
import math
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

RULES = Path(__file__).resolve().parents[1] / "constraints.json"
SIDES = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")
RADII = ("topLeftRadius", "topRightRadius", "bottomRightRadius", "bottomLeftRadius")
LIMITS = ("minWidth", "maxWidth", "minHeight", "maxHeight")
PROTECTED = {*SIDES, *RADII, "cornerRadius", "opacity", "itemSpacing", "strokeWeight"}
AXES = {"fixed", "container", "content", "conditional", "ratio", "source"}


def require(ok, what):
    if not ok:
        raise ValueError(what)


def policy():
    raw = RULES.read_bytes()
    rules = json.loads(raw)
    require(
        rules["schema"] == 1
        and set(rules["decisions"]) == {f"{i:02}" for i in range(1, 15)}
        and all(rules["decisions"].values()),
        "缺少已确认的 01–14 规则",
    )
    for entry in [rules["icons"], *rules["families"].values()]:
        require(
            entry["width"] in AXES
            and entry["height"] in AXES
            and set(entry["protect"]) <= PROTECTED
            and set(entry["rules"]) <= set(rules["decisions"]),
            "请核实组件规则中的尺寸、字段和决策编号",
        )
    return rules, sha256(raw).hexdigest()


def bindings(value, keys, path=""):
    """Use keys rather than file-local variable IDs, including paint arrays."""
    if isinstance(value, list):
        return {
            k: v
            for i, child in enumerate(value)
            for k, v in bindings(child, keys, f"{path}[{i}]").items()
        }
    if not isinstance(value, dict):
        return {}
    if value.get("type") == "VARIABLE_ALIAS":
        return {path: keys.get(value.get("id"))}
    return {
        k: v
        for field, child in value.items()
        for k, v in bindings(child, keys, f"{path}.{field}" if path else field).items()
    }


def _text(segment, styles):
    result = {
        k: segment[k] for k in ("fontSize", "lineHeight", "fontName", "letterSpacing") if k in segment
    }
    key = (segment.get("style") or {}).get("key") or styles.get(segment.get("textStyleId"))
    if key:
        result["styleKey"] = key
    return result


def _geometry(node, extra):
    if "w" not in node:
        return {k: node[k] for k in (*PROTECTED, *LIMITS, "width", "height") if node.get(k) is not None}
    v = {"width": node["w"], "height": node["h"], "opacity": node.get("opacity", 1)}
    if "r" in node:
        v["cornerRadius"] = node["r"]
        v.update(dict.fromkeys(RADII, node["r"]))
    if "gap" in node:
        v["itemSpacing"] = node["gap"]
    v.update(zip(SIDES, node.get("pad", [])))
    v.update(zip(RADII, extra.get("corners", [])))
    v.update({k: extra[k] for k in (*LIMITS, "strokeWeight") if k in extra})
    return v


def _mode(family, props, axis, sizing, requested):
    if requested == "source":
        return {"HUG": "content", "FILL": "container", "FIXED": "fixed"}.get(sizing, "conditional")
    # The same family can contain different layout strategies.
    if family == "261:656":
        return "content" if props.get("style") == "text" else "fixed"
    if family == "264:1928":
        style = props.get("style", "")
        if style.startswith("box"):
            return "fixed"
        if style.startswith("inline") and axis == "height":
            return "content"
        return "container"
    if family == "97:920":
        return "content" if axis == "width" and props.get("style") == "default" else "fixed"
    if family == "101:361" and axis == "height" and props.get("style") == "single":
        return "fixed"
    if family == "58:137" and axis == "height":
        return "ratio" if props.get("style") in ("Image only", "with image") else "content"
    if family == "62:325" and axis == "height":
        return "content" if props.get("height") == "hug" else "ratio"
    if family == "245:681" and axis == "height" and props.get("style") == "default":
        return "content"
    return requested


def _variants(tree, facts, variables, styles, live=None):
    """Keep source paths, not a global list of permissible overrides.

    For example a 12 px button padding from a list is never a second legal
    padding for a stand-alone button. Explicit overrides belong to that slot.
    """
    fields, children = {}, {}
    segments = {}
    if live:
        for s in live["text_slots"]:
            segments.setdefault(s.get("id"), []).append(s)

    def visit(n, owner, visible):
        kind, node_id = n["type"], n["id"]
        path = node_id.lstrip("I")
        visible = visible and n.get("visible", True) and n.get("opacity", 1) > 0
        dims = _geometry(n, facts if n is tree else {})
        vs = {**variables, **{k: (v or {}).get("key") for k, v in n.get("variables", {}).items()}}
        binds = bindings(n.get("bound", n.get("boundVariables", {})), vs)
        if n is tree:
            fields.update(values=dims, bindings=binds)
        else:
            entry = {"type": kind, "owner": owner, "visible": visible, "order": len(children)}
            if binds:
                entry["bindings"] = binds
            if kind == "INSTANCE":
                if live:
                    main = n.get("main_component") or {}
                    key = main.get("key")
                    original = facts.get("instances", {}).get(node_id)
                    scale = n.get(
                        "scale_factor", original[1] if original and original[0] == key else None
                    )
                else:
                    key, scale = facts["instances"][node_id]
                entry.update(key=key, scale=scale, values=dims, name=n["name"])
                owner = path
            elif kind == "TEXT":
                segs = segments.get(node_id, []) if live else n.get("segments", [])
                entry["styles"] = [_text(s, styles) for s in segs]
            elif kind in ("FRAME", "SLOT", "RECTANGLE", "ELLIPSE", "VECTOR", "LINE"):
                entry["name"] = n["name"]
                # Keep the same properties across compact and live source reads.
                # Per-edge radius and stroke evidence is available on live roots.
                entry["values"] = {
                    k: v
                    for k, v in dims.items()
                    if k in (*SIDES, "cornerRadius", "itemSpacing", "opacity")
                }
                if "w" in n:
                    entry["size"] = [n["w"], n["h"]]
                else:
                    entry["size"] = [n["width"], n["height"]]
            if kind in ("INSTANCE", "TEXT") or entry.get("bindings") or entry.get("values"):
                children[path] = entry
        for child in n.get("children", []):
            visit(child, owner, visible)

    visit(tree, "", True)
    return fields, children


def _record(row, tree, facts, variables, styles, rule, live=None):
    source, slots = _variants(tree, facts, variables, styles, live)
    values = source["values"]
    fid = row["familyId"]
    props = row["properties"]
    sizing = tree.get("sizing", [tree.get("layoutSizingHorizontal"), tree.get("layoutSizingVertical")])
    modes = {
        axis: _mode(fid, props, axis, size, rule[axis]) for axis, size in zip(("width", "height"), sizing)
    }
    fixed = {k: values[k] for k in rule["protect"] if k in values}
    fixed.update({k: values[k] for k, m in modes.items() if m == "fixed"})
    if fid == "38:9":
        button_height = {"large": 48, "medium": 40, "small": 32}.get(props.get("size"))
        require(button_height == values["height"], f"{row['id']} 按钮规格和已确认的高度不一致")
    if fid == "97:953":
        size = props.get("size")
        require(
            size in ("16", "20", "24", "32", "48", "56", "64", "80")
            and int(size) == values["width"] == values["height"],
            f"{row['id']} 头像尺寸不在已确认范围内",
        )
    if fid == "861:899":
        require(
            props.get("样式")
            in {
                "实底红",
                "浅底青绿",
                "浅底蓝",
                "浅底蓝紫",
                "浅底紫",
                "浅底粉",
                "浅底红",
                "浅底金",
                "浅底棕",
            },
            f"{row['id']} 标签配色未经确认",
        )
    if fid == "110:481":
        require(
            props.get("style") in ("64", "88") and int(props["style"]) == values["height"],
            f"{row['id']} 列表行高与已确认的规格不符",
        )
    return {
        "id": row["id"],
        "family_id": fid,
        "family_key": row.get("familyKey"),
        "family": row["family"],
        "variant": row["name"],
        "properties": props,
        "logical_size": [values["width"], values["height"]],
        "sizing": sizing,
        **modes,
        "rules": rule["rules"],
        "fixed_values": fixed,
        "bounds": {k: values[k] for k in LIMITS if k in values},
        "bindings": source["bindings"],
        "children": slots,
    }


def derive(catalog, selected=()):
    rules, policy_hash = policy()
    require(catalog.key == rules["file_key"], "该源库没有对应的梨花组件规则")
    facts = catalog.resource("data/component-facts.json")
    require(set(facts) == set(catalog.rows), "嵌套来源缺失或多余，请核对快照")
    variables = {r["id"]: r["key"] for r in catalog.resource("data/variables.json")}
    styles = {r["id"]: r["key"] for r in catalog.resource("data/typography.json")}
    groups, components = {}, {}
    for row in catalog.rows.values():
        node, fid = row["id"], row["familyId"]
        rule = rules["families"].get(fid)
        if rule is None and row["family"].startswith("Icon/"):
            rule = rules["icons"]
        require(
            rule and rule.get("name", row["family"]) == row["family"],
            f"{fid} {row['family']} 缺少已核实的组件规则，需核对更新范围",
        )
        groups[fid] = rule
        src = facts[node]
        require(src["key"] == row["key"], f"{node} 嵌套来源所属的变体不匹配")
        tree = json.loads(catalog.read(row["tree"], row["treeSha256"]))
        require(
            tree["id"] == node
            and tree["key"] == row["key"]
            and tree["name"] == row["name"]
            and [tree["w"], tree["h"]] == [row["w"], row["h"]],
            f"{node} 源节点与索引不一致",
        )
        comp = _record(row, tree, src, variables, styles, rule)
        nested = {k: v for k, v in comp["children"].items() if v["type"] == "INSTANCE"}
        require(
            set(nested) == {s.lstrip("I") for s in src["instances"]}
            and all(v["key"] and math.isfinite(v["scale"]) and v["scale"] > 0 for v in nested.values()),
            f"{node} 内部组件来源不完整",
        )
        components[row["key"]] = comp
    require(set(rules["families"]) <= set(groups), "当前库缺少规则指定的组件组")
    # Fresh MCP reads take priority. Never identify a foreign same-name component as a catalog entry.
    for live in selected:
        key, fid = live["key"], live["family_id"]
        require(live["source_file_key"] == catalog.key, "当轮选件源库不匹配")
        require(
            fid in groups and groups[fid].get("name", live["family"]) == live["family"],
            f"{live['family']} 没有匹配的组件组规则",
        )
        prior = components.get(key)
        if prior:
            require(
                prior["id"] == live["id"]
                and prior["family_id"] == fid
                and prior["family"] == live["family"]
                and (not live.get("family_key") or live["family_key"] == prior["family_key"]),
                "实时组件 key 和源库身份冲突",
            )
        local = live.get("local_reference")
        if local:
            require(
                prior and local["catalog_sha256"] == catalog.meta["hashes"]["catalog.json"],
                "选图后本地库已更新，请在准备阶段重查",
            )
        row = {
            "id": live["id"],
            "name": live["variant"],
            "family": live["family"],
            "familyId": fid,
            "familyKey": live.get("family_key"),
            "properties": live["properties"],
        }
        fresh = _record(
            row,
            live["attributes"],
            facts[live["id"]] if prior else {},
            variables,
            styles,
            groups[fid],
            live,
        )
        if prior and local:
            require(
                prior["logical_size"] == fresh["logical_size"]
                and prior["variant"] == fresh["variant"]
                and prior["properties"] == fresh["properties"],
                "请按实际源库重查变体",
            )
            for field, value in prior["fixed_values"].items():
                if field in fresh["fixed_values"]:
                    require(
                        math.isclose(fresh["fixed_values"][field], value, abs_tol=0.001),
                        f"{live['id']} 源库 {field} 已变化，请核实后单独导出",
                    )
            # Older MCP reads can lack individual fields, never erase known guards.
            fresh["fixed_values"] = {**prior["fixed_values"], **fresh["fixed_values"]}
            if "children" not in live["attributes"]:
                fresh["children"] = prior["children"]
            if "boundVariables" not in live["attributes"]:
                fresh["bindings"] = prior["bindings"]
        fresh["live"] = True
        components[key] = fresh
    return {
        "schema": 1,
        "file_key": catalog.key,
        "snapshot_date": catalog.meta["snapshot_date"],
        "catalog_sha256": catalog.meta["hashes"]["catalog.json"],
        "facts_sha256": catalog.meta["hashes"]["data/component-facts.json"],
        "policy_sha256": policy_hash,
        "decisions": rules["decisions"],
        "families": groups,
        "components": components,
    }


def external(selected):
    """A separately specified file gets only its own live data, never local keys."""
    rules, policy_hash = policy()
    key = selected[0]["source_file_key"]
    entries, groups = {}, {}
    for live in selected:
        require(live["source_file_key"] == key, "不同源库的选件须分开核实")
        fid = "external/" + live["family_id"]
        groups[fid] = {
            "width": "source",
            "height": "source",
            "rules": ["01", "14"],
            "protect": sorted(PROTECTED),
            "fixed": "保护该源组件的关键尺寸、样式与绑定。",
            "editable": "仅按真实槽位调整业务内容。",
            "review": "非默认源库，核对该源库的实际可调范围。",
        }
        row = {
            "id": live["id"],
            "name": live["variant"],
            "family": live["family"],
            "familyId": fid,
            "familyKey": live.get("family_key"),
            "properties": live["properties"],
        }
        item = _record(row, live["attributes"], {}, {}, {}, groups[fid], live)
        item.update(live=True, source_family_id=live["family_id"])
        entries[live["key"]] = item
    return {
        "schema": 1,
        "file_key": key,
        "policy_sha256": policy_hash,
        "decisions": rules["decisions"],
        "families": groups,
        "components": entries,
        "external": True,
    }


def describe(contract, key):
    row = contract["components"][key]
    rule = contract["families"][row["family_id"]]
    return {
        **row,
        "key": key,
        "policy": rule,
        "decisions": {k: contract["decisions"][k] for k in rule["rules"]},
    }


def verify(catalog):
    record = derive(catalog)
    modes = Counter()
    nested = 0
    for entry in record["components"].values():
        modes[entry["width"] + "/" + entry["height"]] += 1
        nested += sum(v["type"] == "INSTANCE" for v in entry["children"].values())
    return {
        "decisions": len(record["decisions"]),
        "families": len(record["families"]),
        "components": len(record["components"]),
        "nested_instances": nested,
        "sizing": dict(modes),
        "policy_sha256": record["policy_sha256"],
    }


def compare(catalog, candidate):
    """List changed constraints by node while preserving the user's policy file."""
    a, b = derive(catalog), derive(candidate)
    before = {row["id"]: dict(row, key=k) for k, row in a["components"].items()}
    after = {row["id"]: dict(row, key=k) for k, row in b["components"].items()}
    shared = sorted(set(before) & set(after))
    return {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": {
            k: sorted(f for f in set(before[k]) | set(after[k]) if before[k].get(f) != after[k].get(f))
            for k in shared
            if before[k] != after[k]
        },
    }


if __name__ == "__main__":
    from lihua_catalog import DEFAULT, Catalog

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("verify")
    sub.add_parser("compare").add_argument("candidate", type=Path)
    show = sub.add_parser("show")
    show.add_argument("ids", nargs="+")
    args = parser.parse_args()
    try:
        catalog = Catalog(args.root)
        if args.action == "verify":
            result = verify(catalog)
        elif args.action == "compare":
            result = compare(catalog, Catalog(args.candidate))
        else:
            contract = derive(catalog)
            result = [describe(contract, catalog.rows[node]["key"]) for node in args.ids]
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        sys.exit(f"BLOCKED: {exc}")
