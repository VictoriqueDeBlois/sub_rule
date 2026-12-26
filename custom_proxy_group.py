#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为当前供应商生成 Subconverter/Clash 分组配置。

设计原则：
1. 业务规则组和粗粒度属性组使用 ``select``，由用户手动选择策略。
2. “线路 + 地区 + 特殊属性”细分组使用 ``url-test`` 自动测速。
3. 常规、家宽、IPv6、测试节点互相隔离。
4. 读取完整的 pref.ini，只替换两个“设置分组标志位”之间的内容。
5. 自动组均限定倍率和主要地区，其他地区仅手选。
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


GROUP_MARKER = ";设置分组标志位"
TEST_URL = "http://www.gstatic.com/generate_204"
TEST_INTERVAL = "300,5,50"
GITHUB_CDN_BASE = "https://testingcf.jsdelivr.net/gh"
RAW_GITHUB_URL_PATTERN = re.compile(
    r"https://raw\.githubusercontent\.com/"
    r"(?P<owner>[^/\s,]+)/(?P<repo>[^/\s,]+)/"
    r"(?:(?:refs/heads/)?)(?P<ref>[^/\s,]+)/(?P<path>[^\s,]+)"
)

# 供应商会把公告和分隔线伪装成节点，所有正常匹配都应排除它们。
META_NODE_PATTERN = r"(?:👇|不显示(?:[xX×]?2)?节点|V5专线-(?:广州|上海)入口|-{10,})"
IPV6_PATTERN = r"(?:[iI][pP][vV]6)"
HOME_PATTERN = r"(?:家宽)"
TEST_NODE_PATTERN = r"(?:测试)"
RATE_PATTERNS = {
    "1x": r"(?:[xX×]1(?!\d|[.]\d))",
    "2x": r"(?:[xX×]2(?!\d|[.]\d))",
}


@dataclass(frozen=True)
class Region:
    key: str
    name: str
    emoji: str
    pattern: str | None


@dataclass(frozen=True)
class Family:
    key: str
    name: str
    emoji: str
    pattern: str
    implicit_rate: str | None = None


@dataclass(frozen=True)
class AutoGroup:
    name: str
    pattern: str
    family: str | None
    region: str | None
    attribute: str
    rate: str | None = None

    def to_ini(self) -> str:
        return (
            f"custom_proxy_group={self.name}`url-test`{self.pattern}`"
            f"{TEST_URL}`{TEST_INTERVAL}"
        )


REGIONS = (
    Region("hk", "香港", "🇭🇰", r"(?:香港)"),
    Region("tw", "台湾", "🇹🇼", r"(?:台湾)"),
    Region("jp", "日本", "🇯🇵", r"(?:日本|沪-日)"),
    Region("kr", "韩国", "🇰🇷", r"(?:韩国)"),
    Region("sg", "新加坡", "🇸🇬", r"(?:新加坡)"),
    Region("us", "美国", "🇺🇸", r"(?:美国|沪-美)"),
    Region("other", "其他地区", "🌍", None),
)

FAMILIES = (
    Family("v5", "V5专属", "💎", r"(?:【V5专属】)"),
    Family("peak", "极速晚高峰", "⚡", r"(?:【极速晚高峰2】)", "2x"),
    Family("iplc", "IPLC", "🛫", r"(?:【IPLC】)", "1x"),
)

REGION_BY_KEY = {region.key: region for region in REGIONS}
FAMILY_BY_KEY = {family.key: family for family in FAMILIES}
MAIN_REGION_PATTERN = "(?:" + "|".join(
    region.pattern.removeprefix("(?:").removesuffix(")")
    for region in REGIONS
    if region.pattern is not None
) + ")"

# 线路细分组也只测速指定倍率，其他倍率仍可从手动菜单选择。
FAMILY_RATES = {"v5": "2x", "peak": "2x", "iplc": "1x"}
NORMAL_LAYOUT = {
    "v5": ("hk", "tw", "jp", "kr", "sg", "us"),
    "peak": ("hk", "tw", "jp", "sg", "us"),
    "iplc": ("hk", "tw", "jp", "kr", "sg", "us"),
}

HOME_LAYOUT = (
    ("v5", "hk"),
    ("v5", "us"),
    ("v5", "jp"),
    ("peak", "hk"),
    ("iplc", "hk"),
)

IPV6_LAYOUT = (
    ("iplc", "hk"),
    ("iplc", "jp"),
    ("iplc", "sg"),
)

OTHER_GROUP = "🌍 其他地区"

# 保留旧配置中各业务组的首选策略。
DIRECT_FIRST_RULES = {
    "✔ ZJU内网",
    "📺 哔哩哔哩",
    "🌏 国内媒体",
    "📢 谷歌FCM",
    "Ⓜ️ 微软Bing",
    "Ⓜ️ 微软云盘",
    "Ⓜ️ 微软服务",
    "🍎 苹果服务",
    "🎮 游戏平台",
    "🎮 暴雪",
    "🎶 网易音乐",
}


def _alternation(patterns: Iterable[str]) -> str:
    return "(?:" + "|".join(patterns) + ")"


def build_pattern(
    *,
    family: Family | None = None,
    region: Region | None = None,
    rate: str | None = None,
    attribute: str = "normal",
    extra_required: Sequence[str] = (),
) -> str:
    """构造与节点属性无关顺序的正则表达式。"""

    required: list[str] = []
    excluded: list[str] = [META_NODE_PATTERN, TEST_NODE_PATTERN]

    if family is not None:
        required.append(family.pattern)

    if region is not None:
        if region.pattern is None:
            excluded.append(MAIN_REGION_PATTERN)
        else:
            required.append(region.pattern)

    if rate is not None:
        # 仅在无显式倍率时使用线路默认值，避免 IPLC X2 同时进入 1x。
        defaults = [f.pattern for f in FAMILIES if f.implicit_rate == rate]
        implicit = rf"^(?!.*[xX×]\d).*{_alternation(defaults)}"
        required.append(_alternation((RATE_PATTERNS[rate], implicit)))

    if attribute == "normal":
        excluded.extend((HOME_PATTERN, IPV6_PATTERN))
    elif attribute == "home":
        required.append(HOME_PATTERN)
        excluded.append(IPV6_PATTERN)
    elif attribute == "ipv6":
        required.append(IPV6_PATTERN)
        excluded.append(HOME_PATTERN)
    elif attribute == "all":
        pass  # 手动其他地区同时展示家宽和 IPv6
    elif attribute == "test":
        required.append(TEST_NODE_PATTERN)
        excluded = [META_NODE_PATTERN]
    else:
        raise ValueError(f"未知节点属性: {attribute}")

    required.extend(extra_required)
    negative = "".join(f"(?!.*{pattern})" for pattern in excluded)
    positive = "".join(f"(?=.*{pattern})" for pattern in required)
    return f"^{negative}{positive}.*$"


def build_auto_groups() -> list[AutoGroup]:
    groups: list[AutoGroup] = []
    for region in REGIONS:
        if region.pattern is None:
            continue
        for rate in RATE_PATTERNS:
            groups.append(AutoGroup(
                name=f"{region.emoji} {region.name} · {rate}",
                pattern=build_pattern(region=region, rate=rate),
                family=None, region=region.key, attribute="normal", rate=rate,
            ))
    for rate, pattern in rate_patterns().items():
        emoji = "💰" if rate == "1x" else "🚀"
        groups.append(AutoGroup(
            name=f"{emoji} {rate}节点", pattern=pattern,
            family=None, region=None, attribute="normal", rate=rate,
        ))

    normal = [(key, region) for key, regions in NORMAL_LAYOUT.items() for region in regions]
    for attribute, suffix, layout in (
        ("normal", "", normal),
        ("home", "·家宽", HOME_LAYOUT),
        ("ipv6", "·IPv6", IPV6_LAYOUT),
    ):
        for family_key, region_key in layout:
            family = FAMILY_BY_KEY[family_key]
            region = REGION_BY_KEY[region_key]
            rate = FAMILY_RATES[family_key]
            groups.append(AutoGroup(
                name=f"♻️ {family.name}·{region.name}{suffix} · {rate}",
                pattern=build_pattern(family=family, region=region, attribute=attribute, rate=rate),
                rate=rate,
                family=family_key,
                region=region_key,
                attribute=attribute,
            ))

    return groups


def group_refs(names: Iterable[str]) -> list[str]:
    return [f"[]{name}" for name in names]


def select_group(name: str, options: Sequence[str], pattern: str | None = None) -> str:
    tokens = list(options)
    if pattern:
        tokens.append(pattern)
    if not tokens:
        raise ValueError(f"手动组 {name} 没有任何选项")
    return f"custom_proxy_group={name}`select`" + "`".join(tokens)


def auto_names(
    groups: Sequence[AutoGroup],
    *,
    family: str | None = None,
    region: str | None = None,
    attribute: str | None = None,
) -> list[str]:
    return [
        group.name
        for group in groups
        if (family is None or group.family == family)
        and (region is None or group.region == region)
        and (attribute is None or group.attribute == attribute)
        and group.family is not None
    ]


def rate_patterns() -> dict[str, str]:
    return {
        rate: build_pattern(rate=rate, extra_required=(MAIN_REGION_PATTERN,))
        for rate in RATE_PATTERNS
    }


def other_pattern() -> str:
    return build_pattern(region=REGION_BY_KEY["other"], attribute="all")


def build_coarse_groups(auto_groups: Sequence[AutoGroup]) -> tuple[list[str], list[str]]:
    """返回粗分组配置行及可暴露给业务规则组的粗分组名称。"""

    lines = [select_group(OTHER_GROUP, [], other_pattern())]
    exposed_names = [OTHER_GROUP]

    for family in FAMILIES:
        name = f"{family.emoji} {family.name}"
        lines.append(
            select_group(
                name,
                group_refs(auto_names(auto_groups, family=family.key, attribute="normal")),
                build_pattern(family=family, attribute="normal"),
            )
        )
        exposed_names.append(name)

    for name, pattern in (
        ("🏙️ 沪入口", r"沪(?:港|日)?-"),
        ("🌆 广入口", r"广(?:港|日)?-"),
    ):
        lines.append(select_group(name, [], build_pattern(extra_required=(pattern,))))
        exposed_names.append(name)

    home_name = "🏠 家宽节点"
    lines.append(
        select_group(
            home_name,
            group_refs(auto_names(auto_groups, attribute="home")),
            build_pattern(attribute="home"),
        )
    )
    exposed_names.append(home_name)

    ipv6_name = "🌐 IPv6节点"
    lines.append(
        select_group(
            ipv6_name,
            group_refs(auto_names(auto_groups, attribute="ipv6")),
            build_pattern(attribute="ipv6"),
        )
    )
    exposed_names.append(ipv6_name)

    return lines, exposed_names


def parse_ruleset_names(pref_text: str) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for raw_line in pref_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("ruleset="):
            continue
        name = line.removeprefix("ruleset=").split(",", 1)[0].strip()
        if name and name not in {"DIRECT", "REJECT"} and name not in seen:
            names.append(name)
            seen.add(name)
    return names


def routing_choices(groups: Sequence[AutoGroup], preferred: Sequence[str] = ()) -> list[str]:
    """业务直接引用自动组。常规线路细分仍可从对应线路菜单进入。"""
    regions = [r.key for r in REGIONS]
    order = list(dict.fromkeys([*preferred, *regions]))
    choices = [g.name for key in order for g in groups
               if g.family is None and g.region == key]
    choices.extend(g.name for g in groups if g.family is None and g.region is None)
    return choices


def business_options(
    rule_name: str,
    auto_groups: Sequence[AutoGroup],
    coarse_names: Sequence[str],
) -> list[str]:
    preferred = {
        "💬 Ai平台": ("us", "jp"),
        "📺 巴哈姆特": ("tw",),
        "🎮 Blue Archive 国际服": ("tw",),
        "🎮 Blue Archive 日服": ("jp",),
        "🎮 学园偶像大师": ("jp",),
        "💬 Slack": ("jp", "sg", "us"),
        "📦 Unity 下载": ("jp",),
        "🎮 Steam 登录": ("tw",),
        "🎮 DMM": ("jp",),
        "📺 哔哩哔哩": ("hk", "tw"),
    }.get(rule_name, ())
    choices = routing_choices(auto_groups, preferred)
    special = [g.name for g in auto_groups if g.attribute != "normal"]
    if rule_name in {"🎮 学园偶像大师", "📦 Unity 下载"}:
        # 默认用日本倍率组。只用一条过滤器，供需要固定出口时手选常规日本节点。
        return [
            *group_refs([*choices, "🚀 节点选择", *coarse_names, *special]),
            "[]DIRECT", build_pattern(region=REGION_BY_KEY["jp"]),
        ]

    primary = [*choices, "🚀 节点选择"] if rule_name == "💬 Slack" else ["🚀 节点选择", *choices]
    proxy_catalog = group_refs([*primary, *coarse_names, *special])
    if rule_name in {"🎮 Blue Archive 国际服", "🎮 Blue Archive 日服", "🎮 Steam 登录", "💬 Slack"}:
        # 优先固定节点，改名后仍可手选同地区节点，避免 smart 逐连接切换。
        region = REGION_BY_KEY[preferred[0]]
        preferred_node = (r"^【IPLC】专线-日本07-new1$" if region.key == "jp"
                          else r"^【IPLC】专线-台湾05-new1$")
        return [
            preferred_node,
            f"(?!{preferred_node})" + build_pattern(region=region),
            *proxy_catalog, "[]DIRECT",
        ]
    if rule_name == "🎯 全球直连":
        return ["[]DIRECT", "[]🚀 节点选择"]
    if rule_name in {"🛑 广告拦截", "🍃 应用净化"}:
        return ["[]REJECT", "[]DIRECT"]
    if rule_name == "🎶 网易音乐":
        return [
            "[]DIRECT",
            *proxy_catalog,
            r"(?:网易|音乐|解锁|Music|NetEase)",
        ]
    if rule_name in DIRECT_FIRST_RULES:
        return ["[]DIRECT", *proxy_catalog]
    return [*proxy_catalog, "[]DIRECT"]


def build_group_section(pref_text: str) -> str:
    auto_groups = build_auto_groups()
    coarse_lines, coarse_names = build_coarse_groups(auto_groups)

    root_names = [*routing_choices(auto_groups), *coarse_names]
    # 测试节点只在总入口手动匹配，避免空组。
    root_line = select_group(
        "🚀 节点选择",
        [*group_refs(root_names), "[]DIRECT"],
        build_pattern(attribute="test"),
    )

    rule_lines = [
        select_group(
            rule_name,
            business_options(rule_name, auto_groups, coarse_names),
        )
        for rule_name in parse_ruleset_names(pref_text)
        if rule_name != "🚀 节点选择"
    ]

    sections = [
        ";由 custom_proxy_group.py 自动生成，请勿手动编辑",
        f";自动测速组: {len(auto_groups)} 个；手动粗分组: {len(coarse_lines)} 个",
        ";所有自动组限定倍率；其他地区仅手动选择",
        "",
        ";总入口",
        root_line,
        "",
        ";业务规则组：每个规则组均可直接选择不同的自动细分策略",
        *rule_lines,
        "",
        ";手动粗分组",
        *coarse_lines,
        "",
        ";自动细分组：地区、倍率、线路和特殊属性",
        *(group.to_ini() for group in auto_groups),
    ]
    return "\n".join(sections).rstrip() + "\n"


def replace_group_section(pref_text: str, generated_section: str) -> str:
    lines = pref_text.splitlines(keepends=True)
    marker_indexes = [
        index for index, line in enumerate(lines) if line.strip() == GROUP_MARKER
    ]
    if len(marker_indexes) != 2:
        raise ValueError(
            f"pref.ini 必须恰好包含两个 {GROUP_MARKER!r}，实际找到 {len(marker_indexes)} 个"
        )

    start, end = marker_indexes
    newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    rendered = generated_section.replace("\n", newline)
    if not lines[start].endswith(("\n", "\r")):
        lines[start] += newline
    return "".join(lines[: start + 1]) + rendered + "".join(lines[end:])


def rewrite_github_raw_urls(pref_text: str) -> str:
    """将 GitHub Raw 地址改写为服务器可快速访问的 jsDelivr 地址。"""

    def replace(match: re.Match[str]) -> str:
        return (
            f"{GITHUB_CDN_BASE}/{match.group('owner')}/{match.group('repo')}"
            f"@{match.group('ref')}/{match.group('path')}"
        )

    return RAW_GITHUB_URL_PATTERN.sub(replace, pref_text)


def generate(input_path: Path, output_path: Path) -> tuple[int, int, int]:
    pref_text = input_path.read_text(encoding="utf-8")
    auto_groups = build_auto_groups()
    coarse_lines, _ = build_coarse_groups(auto_groups)
    ruleset_names = parse_ruleset_names(pref_text)
    generated_section = build_group_section(pref_text)
    output_text = replace_group_section(pref_text, generated_section)
    output_text = rewrite_github_raw_urls(output_text)
    output_path.write_text(output_text, encoding="utf-8", newline="")
    business_rule_count = sum(name != "🚀 节点选择" for name in ruleset_names)
    return business_rule_count, len(coarse_lines), len(auto_groups)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("pref.ini"))
    parser.add_argument("--output", type=Path, default=Path("pref_generated.ini"))
    return parser.parse_args()


def main() -> None:
    # 统一为 UTF-8，避免 Windows 默认 GBK 导致中文摘要乱码。
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    rule_count, coarse_count, auto_count = generate(args.input, args.output)
    # Windows 终端可能仍使用 GBK，避免在命令行摘要中输出 emoji。
    print("配置生成完成")
    print(f"  - 业务规则组: {rule_count} 个")
    print(f"  - 手动粗分组: {coarse_count} 个")
    print(f"  - 自动细分组: {auto_count} 个")
    print(f"  - 输出文件: {args.output}")


if __name__ == "__main__":
    main()
