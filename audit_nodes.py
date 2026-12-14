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
        if re.search(generator.other_pattern(), name):
            counts["手动其他地区"] += 1
            if hits:
                errors.append((index, "其他地区进入自动组"))
            continue
        attribute = "home" if "家宽" in name else "ipv6" if "ipv6" in name.lower() else "normal"
        counts[attribute] += 1
        regional = [g for g in hits if g.region and (not g.family or attribute != "normal")]
        if len(regional) != 1 or any(g.attribute != attribute for g in hits):
            errors.append((index, "地区或属性匹配错误"))
        if attribute == "normal":
            global_hits = [g for g in hits if g.region is None]
            if len(global_hits) != 1:
                errors.append((index, "跨地区倍率组不唯一"))
        if "rate" in node and any(float(g.rate[:-1]) != float(node["rate"]) for g in hits):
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
