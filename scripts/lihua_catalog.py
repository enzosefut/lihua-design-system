#!/usr/bin/env python3
"""Read a manually published Lihua snapshot. No network calls, exports or writes."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct
import sys
from urllib.parse import urlparse, parse_qs
from zlib import crc32

DEFAULT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checksum(data):
    return sha256(data).hexdigest()


def png_size(data):
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), "PNG 文件头不完整")
    offset, size, image = 8, None, False
    while offset + 12 <= len(data):
        count, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + count
        require(
            end + 4 <= len(data)
            and crc32(data[offset + 4 : end]) == struct.unpack_from(">I", data, end)[0],
            "PNG 数据被截断或损坏",
        )
        if size is None:
            require(kind == b"IHDR" and count == 13, "不含 PNG 宽高")
            size = list(struct.unpack_from(">II", data, offset + 8))
            require(min(size) > 0, "PNG 宽高无效")
        if kind == b"IDAT" and count:
            image = True
        if kind == b"IEND":
            require(image and count == 0 and len(data) == end + 4, "PNG 结尾无效")
            return size
        offset = end + 4
    raise ValueError("PNG 文件不完整")


class Catalog:
    def __init__(self, root=DEFAULT):
        self.root = Path(root).expanduser().resolve()
        self.meta = json.loads(self.read("snapshot.json"))
        self.key = self.meta["file_key"]
        require(
            self.meta["schema"] == 1 and re.fullmatch("[A-Za-z0-9]+", self.key), "切图库版本或文件 key 无效"
        )
        self.rows = {}
        keys = set()
        for row in self.resource("catalog.json"):
            node, key = row["id"], row["key"]
            require(node not in self.rows and key and key not in keys, f"{node} 节点或 key 重复")
            url = urlparse(row["url"])
            require(
                row["sourceFileKey"] == self.key
                and url.hostname == "www.figma.com"
                and url.path.rstrip("/") == "/design/" + self.key
                and parse_qs(url.query).get("node-id") == [node.replace(":", "-")],
                f"{node} 源文件或节点链接不一致",
            )
            self.rows[node] = row
            keys.add(key)
        require(len(self.rows) == self.meta["component_count"], "目录没有覆盖本次发布数量")

    def read(self, relative, expected=None):
        target = self.root / relative
        require(
            not Path(relative).is_absolute()
            and ".." not in Path(relative).parts
            and target == target.resolve()
            and target.is_file(),
            f"本地文件缺失或不是库内实际文件 {relative}",
        )
        data = target.read_bytes()
        require(
            expected is None or checksum(data) == expected, f"{relative} 与已发布快照不一致，请核实手动更新"
        )
        return data

    def resource(self, name):
        return json.loads(self.read(name, self.meta["hashes"][name]))

    def component(self, node, *, allow_empty=False):
        require(node in self.rows, f"{node} 不在本地快照中，请核对源库和版本")
        r = self.rows[node]
        if not allow_empty and not r.get("imagegenInput"):
            raise ValueError(
                f"{node} 无可见独立切图。请按实际用途另查上层组件 {r.get('parentReferenceId', '')}"
            )
        stem = node.replace(":", "-")
        require(
            r["tree"] == "data/node-" + stem + ".json"
            and r["reference"].startswith("references/")
            and Path(r["reference"]).name == stem + ".png",
            f"{node} 文件映射错误",
        )
        tree = json.loads(self.read(r["tree"], r["treeSha256"]))
        require(
            tree["type"] == "COMPONENT" and all(tree[k] == r[k] for k in ("id", "name", "w", "h", "key")),
            f"{node} 与节点树不一致",
        )
        data = self.read(r["reference"], r["sha256"])
        size = png_size(data)
        require(size == r["pngSize"], f"{node} PNG 记录尺寸不符")
        if r.get("imagegenInput"):
            require(
                r["inputRole"] == "component_appearance_only"
                and r["imagegenInput"] == r["reference"]
                and size != [1, 1],
                f"{node} 切图不可用",
            )
        else:
            parent = self.rows.get(r.get("parentReferenceId"), {})
            require(
                r["scope"] == "内部"
                and r["inputRole"] == "structure_only"
                and parent.get("imagegenInput")
                and parent.get("scope") == "主库",
                f"{node} 缺有效的上层组件来源",
            )
        return r, data

    def match(self, live):
        """The local PNG provides appearance only. Online node metadata remains authoritative."""
        node = live["id"]
        r, data = self.component(node)
        for field, remote in [
            ("sourceFileKey", "source_file_key"),
            ("familyId", "family_id"),
            ("family", "family"),
            ("key", "key"),
            ("name", "variant"),
        ]:
            require(r[field] == live.get(remote), f"{node} 的 {field} 与本轮 Figma 不一致，请核对来源")
        if live.get("family_key"):
            require(r["familyKey"] == live["family_key"], f"{node} 组件组 key 已变化")
        require(
            len(live["logical_size"]) == 2
            and all(
                math.isclose(x, y, rel_tol=0, abs_tol=0.001)
                for x, y in zip((r["w"], r["h"]), live["logical_size"])
            ),
            f"{node} 逻辑尺寸已改变",
        )
        require(r["properties"] == live["properties"], f"{node} 变体属性已改变")
        evidence = {
            "source": "local_snapshot",
            "file_key": self.key,
            "snapshot_date": self.meta["snapshot_date"],
            "catalog_sha256": self.meta["hashes"]["catalog.json"],
            "node_id": node,
            "component_key": r["key"],
            "family_id": r["familyId"],
            "family_key": r["familyKey"],
            "family": r["family"],
            "variant": r["name"],
            "logical_size": [r["w"], r["h"]],
            "properties": r["properties"],
            "tree_sha256": r["treeSha256"],
            "path": str(self.root / r["imagegenInput"]),
            "sha256": r["sha256"],
            "png_size": r["pngSize"],
        }
        return evidence, data

    def verify(self):
        for name, digest in self.meta["hashes"].items():
            self.read(name, digest)
        manifest = self.resource("data/coverage.json")
        refs, trees, empty = set(), set(), {}
        groups = {g["id"]: g for g in self.resource("data/families.json")}
        require(len(groups) == self.meta["family_count"], "组件组数量不一致")
        counts = {}
        for scope, name in [("主库", "main-inventory"), ("内部", "inventory")]:
            inventory = self.resource("data/" + name + ".json")
            expected = {x["id"] for x in self.rows.values() if x["scope"] == scope}
            require(
                len(inventory) == len(expected) and {x["id"] for x in inventory} == expected,
                scope + "清单不一致",
            )
            counts[scope] = len(expected)
            for entry in inventory:
                require(
                    all(self.rows[entry["id"]][k] == v for k, v in entry.items()),
                    "清单字段不一致 " + entry["id"],
                )
        styles = {s["id"] for s in self.resource("data/typography.json")}
        for node in self.rows:
            r, _ = self.component(node, allow_empty=True)
            group = groups[r["familyId"]]
            require(
                group["key"] == r["familyKey"]
                and group["name"] == r["family"]
                and group["scope"] == r["scope"],
                f"{node} 组件组不一致",
            )
            require(
                all(not t.get("textStyleId") or t["textStyleId"] in styles for t in r["textSlots"]),
                f"{node} 引用未知文字样式",
            )
            refs.add(r["reference"])
            trees.add(r["tree"])
            if not r.get("imagegenInput"):
                empty[node] = r["parentReferenceId"]
        require(
            len(refs) == len(self.rows) == manifest["reference_count"]
            and empty == manifest["structure_only"],
            "切图覆盖记录不一致",
        )
        for names, pattern in [(refs, "references/**/*.png"), (trees, "data/node-*.json")]:
            require(
                names == {str(p.relative_to(self.root)) for p in self.root.glob(pattern)},
                "存在缺失或多余的库文件 " + pattern,
            )
        variables = self.resource("data/variables.json")
        collections = self.resource("data/collections.json")
        require(
            {v["id"] for v in variables} == {vid for c in collections for vid in c["variableIds"]},
            "变量与集合清单不一致",
        )
        return {
            "file_key": self.key,
            "snapshot_date": self.meta["snapshot_date"],
            "families": len(groups),
            "nodes": counts,
            "png": len(refs),
            "imagegen_inputs": len(refs) - len(empty),
            "structure_only": empty,
            "variables": len(variables),
            "typography": len(styles),
        }

    def find(self, terms, limit):
        results = []
        for row in self.rows.values():
            fields = [str(row[k]).casefold() for k in ("family", "familyId", "id", "key", "name", "scope")]
            if not all(any(term.casefold() in field for field in fields) for term in terms):
                continue
            r, _ = self.component(row["id"], allow_empty=True)
            results.append(
                {
                    k: r.get(k)
                    for k in (
                        "id",
                        "family",
                        "familyId",
                        "familyKey",
                        "key",
                        "name",
                        "scope",
                        "w",
                        "h",
                        "description",
                        "properties",
                        "textSlots",
                        "parentReferenceId",
                        "url",
                    )
                }
            )
            results[-1]["imagegenInput"] = (
                str(self.root / r["imagegenInput"]) if r.get("imagegenInput") else None
            )
            if len(results) >= limit:
                break
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("verify")
    find = sub.add_parser("find")
    find.add_argument("terms", nargs="+")
    find.add_argument("--limit", type=int, default=12)
    args = parser.parse_args()
    try:
        catalog = Catalog(args.root)
        result = catalog.verify() if args.action == "verify" else catalog.find(args.terms, args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (KeyError, TypeError, OSError, ValueError) as error:
        sys.exit(f"BLOCKED: {error}")
