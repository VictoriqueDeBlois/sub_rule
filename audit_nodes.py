"""在本地核对节点清单，不输出原始节点信息。"""
import argparse
import json
import plistlib
import re
from collections import Counter
from pathlib import Path

import custom_proxy_group as generator


def read_nodes(path):
    raw = path.read_bytes()
    if path.suffix.lower() == ".textclipping":
        raw = plistlib.loads(raw)["UTI-Data"]["public.utf8-plain-text"]
    payload = json.loads(raw)
    return payload["data"] if isinstance(payload, dict) else payload


def audit(nodes):
    groups = generator.build_auto_groups()
    rates = generator.rate_patterns()
    counts = Counter()
    errors = []
    for index, node in enumerate(nodes, 1):
        name = node["name"]
        hits = [g for g in groups if re.search(g.pattern, name)]
        if re.search(generator.META_NODE_PATTERN, name) or "测试" in name:
            counts["跳过"] += 1
            if hits:
                errors.append((index, "非生产节点进入自动组"))
            continue
        details = [g for g in hits if g.family]
        if len(details) != 1:
            errors.append((index, f"细分组命中 {len(details)} 次"))
            continue
        attribute = details[0].attribute
        counts[attribute] += 1
        if (len(hits) == 2) != (attribute == "normal"):
            errors.append((index, "常规测速组与属性不符"))
        if attribute == "normal" and "rate" in node:
            matched = [int(k.removesuffix("x")) for k, pattern in rates.items() if re.search(pattern, name)]
            if matched != [float(node["rate"])]:
                errors.append((index, "倍率不符"))
    return counts, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    counts, errors = audit(read_nodes(parser.parse_args().path))
    print(dict(counts))
    for index, reason in errors:
        print(f"第 {index} 条 {reason}")
    raise SystemExit(bool(errors))
