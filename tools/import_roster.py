#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs/游戏主体.docx 的大纲读成 data/roster.json（装备树）。

只依赖标准库：docx 是 zip，正文在 word/document.xml。
大纲层级来自段落的 w:numPr/w:ilvl（0..5）。
"""

import json
import pathlib
import re
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCX = ROOT / "docs" / "游戏主体.docx"
OUT = ROOT / "data" / "roster.json"


def paragraphs():
    z = zipfile.ZipFile(DOCX)
    xml = z.read("word/document.xml").decode("utf-8")
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S)).strip()
        if not text:
            continue
        m = re.search(r'<w:numPr>.*?<w:ilvl w:val="(\d+)"', p, re.S)
        ilvl = int(m.group(1)) if m else -1
        yield ilvl, text


def build():
    root = {"name": "General Program", "level": -1, "children": []}
    stack = [root]
    for ilvl, text in paragraphs():
        if ilvl < 0:
            root["children"].append({"name": text, "level": 0, "children": []})
            stack = [root, root["children"][-1]]
            continue
        node = {"name": text, "level": ilvl, "children": []}
        while len(stack) > 1 and stack[-1].get("level", 0) >= ilvl:
            stack.pop()
        stack[-1]["children"].append(node)
        stack.append(node)
    return root["children"]


def counts(nodes):
    out = {}
    for n in nodes:
        out[n["name"]] = 1 + len(n["children"])
    return out


def main():
    tree = build()
    OUT.write_text(json.dumps(tree, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"根节点 {len(tree)} 个:")
    for n in tree:
        print(f"  {n['name']:8s}  子节点 {len(n['children'])}")
    total = sum(1 for _ in walk(tree))
    print(f"总节点 {total}，写入 {OUT}")
    return 0


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n["children"])


if __name__ == "__main__":
    sys.exit(main())
