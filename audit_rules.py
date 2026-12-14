"""Audit ordered Subconverter rules against a local snapshot, without network access."""
import argparse
import ipaddress
from collections import Counter
from pathlib import Path


def expand(config, directory):
    for line in config.read_text().splitlines():
        if not line.startswith("ruleset="):
            continue
        policy, url = line[8:].split(",", 1)
        if url.startswith("[]"):
            name, rows = "inline", [url[2:]]
        else:
            name = url.rsplit("/", 1)[1]
            path = Path(name) if Path(name).is_file() else directory / name
            rows = path.read_text(encoding="utf-8-sig").splitlines()
        for row in rows:
            row = row.strip()
            if not row or row.startswith(("#", ";")):
                continue
            kind, _, value = row.partition(",")
            yield kind, value.split(",")[0].lower(), policy, name


def covers(kind, value, other, target):
    if (kind, value) == (other, target):
        return True
    if other in ("DOMAIN", "DOMAIN-SUFFIX"):
        if kind == "DOMAIN-SUFFIX":
            return target == value or target.endswith("." + value)
        if kind == "DOMAIN-KEYWORD":
            return value in target
    return kind == other == "DOMAIN-KEYWORD" and value in target


def audit(rows):
    exact, suffix, keywords, networks = {}, {}, {}, {}
    for kind, value, policy, source in rows:
        key = kind, value
        hits = [exact[key]] if key in exact else []
        if kind in ("DOMAIN", "DOMAIN-SUFFIX"):
            labels = value.split(".")
            hits.extend(suffix[s] for i in range(len(labels))
                        if (s := ".".join(labels[i:])) in suffix)
        if kind.startswith("DOMAIN"):
            hits.extend(v for k, v in keywords.items() if k in value)
        if kind in ("IP-CIDR", "IP-CIDR6"):
            net = ipaddress.ip_network(value, strict=False)
            hits.extend(networks[n] for i in range(net.prefixlen)
                        if (n := net.supernet(new_prefix=i)) in networks)
        if hits:
            _, first, origin = min(hits)
            yield ("duplicate" if key in exact else "covered", origin, source,
                   first, policy, kind, value)
        item = len(exact), policy, source
        exact.setdefault(key, item)
        if kind == "DOMAIN-SUFFIX":
            suffix.setdefault(value, item)
        elif kind == "DOMAIN-KEYWORD":
            keywords.setdefault(value, item)
        elif kind in ("IP-CIDR", "IP-CIDR6"):
            networks.setdefault(net, item)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("pref.ini"))
    parser.add_argument("--directory", type=Path, default=Path(".venv/rules"))
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    rows = list(expand(args.config, args.directory))
    issues = list(audit(rows))
    print(len(rows), Counter(i[0] for i in issues), "different policies",
          sum(i[3] != i[4] for i in issues))
    if args.details:
        for i in issues:
            print(*i, sep="\t")
