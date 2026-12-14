import re
import unittest
from pathlib import Path

import custom_proxy_group as generator


class ProxyGroupGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.groups = generator.build_auto_groups()

    def matching_groups(self, node_name):
        return [
            group.name
            for group in self.groups
            if group.region and (not group.family or group.attribute != "normal") and re.search(group.pattern, node_name)
        ]

    def test_group_names_and_patterns_are_unique_and_valid(self):
        names = [group.name for group in self.groups]
        patterns = [group.pattern for group in self.groups]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(patterns), len(set(patterns)))
        for pattern in patterns:
            re.compile(pattern)

    def test_regular_home_ipv6_and_test_nodes_are_isolated(self):
        cases = {
            "【V5专属】专线-香港01 X2": ["🇭🇰 香港 · 2x"],
            "【V5专属】专线-香港05 X2（家宽）": ["♻️ V5专属·香港·家宽 · 2x"],
            "【IPLC】专线-香港01-IPV6": ["♻️ IPLC·香港·IPv6 · 1x"],
            "【V5专属】专线 沪-美02 X2-测试": [],
        }
        for node, expected in cases.items():
            with self.subTest(node=node):
                self.assertEqual(self.matching_groups(node), expected)

    def test_aliases_and_rates_are_classified_precisely(self):
        cases = {
            "【V5专属】专线 沪-日01 X2": ["🇯🇵 日本 · 2x"],
            "【V5专属】专线 沪-美01 X2": ["🇺🇸 美国 · 2x"],
            "【V5专属】专线 美国03 X1": ["🇺🇸 美国 · 1x"],
            "【极速晚高峰2】日本01×2": ["🇯🇵 日本 · 2x"],
            "【IPLC】专线-英国01": [],
        }
        for node, expected in cases.items():
            with self.subTest(node=node):
                self.assertEqual(self.matching_groups(node), expected)

    def test_multiplier_changes_move_between_pools(self):
        for suffix, expected in [(" X1", ["🇭🇰 香港 · 1x"]), (" X2", ["🇭🇰 香港 · 2x"]),
                                 ("×3", []), ("", [])]:
            self.assertEqual(self.matching_groups("【V5专属】专线-香港01" + suffix), expected)

    def test_other_regions_are_manual_only(self):
        for group in self.groups:
            self.assertIn(group.rate, ("1x", "2x"))
            self.assertNotEqual(group.region, "other")
        for node in ["【IPLC】专线-英国01", "【V5专属】广日-加拿大01-家宽 X2",
                     "【V5专属】沪港-德国01 X2", "【IPLC】专线-英国01-IPV6"]:
            self.assertRegex(node, generator.other_pattern())
            self.assertFalse(any(re.search(g.pattern, node) for g in self.groups))

    def test_business_exposes_region_rate_and_special_strategies(self):
        pref = (
            "[custom]\n"
            "ruleset=💬 Ai平台,https://example.test/ai.list\n"
            ";设置分组标志位\n"
            ";设置分组标志位\n"
            "enable_rule_generator=true\n"
        )
        section = generator.build_group_section(pref)
        ai_line = next(
            line
            for line in section.splitlines()
            if line.startswith("custom_proxy_group=💬 Ai平台`")
        )
        for group in self.groups:
            if group.family is None or group.attribute != "normal":
                self.assertIn(f"[]{group.name}", ai_line)

    def test_generated_group_references_are_defined(self):
        pref = Path("pref.ini").read_text(encoding="utf-8")
        section = generator.build_group_section(pref)
        lines = [
            line for line in section.splitlines() if line.startswith("custom_proxy_group=")
        ]
        names = [line.split("`", 1)[0].removeprefix("custom_proxy_group=") for line in lines]
        self.assertEqual(len(names), len(set(names)))

        defined = set(names) | {"DIRECT", "REJECT"}
        references = {
            match.group(1)
            for line in lines
            for match in re.finditer(r"\[\]([^`]+)", line)
        }
        self.assertEqual(references - defined, set())

    def test_github_raw_urls_are_rewritten_to_fast_cdn(self):
        text = (
            "ruleset=A,https://raw.githubusercontent.com/owner/repo/master/a.list\n"
            "ruleset=B,https://raw.githubusercontent.com/owner/repo/refs/heads/main/b.list\n"
        )
        rewritten = generator.rewrite_github_raw_urls(text)
        self.assertNotIn("raw.githubusercontent.com", rewritten)
        self.assertIn(
            "https://testingcf.jsdelivr.net/gh/owner/repo@master/a.list",
            rewritten,
        )
        self.assertIn(
            "https://testingcf.jsdelivr.net/gh/owner/repo@main/b.list",
            rewritten,
        )


if __name__ == "__main__":
    unittest.main()
