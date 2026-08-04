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
            if group.family is not None and re.search(group.pattern, node_name)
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
            "【V5专属】专线-香港01 X2": ["♻️ V5专属·香港"],
            "【V5专属】专线-香港05 X2（家宽）": ["♻️ V5专属·香港·家宽"],
            "【IPLC】专线-香港01-IPV6": ["♻️ IPLC·香港·IPv6"],
            "【V5专属】专线 沪-美02 X2-测试": [],
        }
        for node, expected in cases.items():
            with self.subTest(node=node):
                self.assertEqual(self.matching_groups(node), expected)

    def test_aliases_and_rates_are_classified_precisely(self):
        cases = {
            "【V5专属】专线 沪-日01 X2": ["♻️ V5专属·日本"],
            "【V5专属】专线 沪-美01 X2": ["♻️ V5专属·美国"],
            "【V5专属】专线 美国03 X1": ["♻️ V5专属·美国"],
            "【极速晚高峰2】日本01×2": ["♻️ 极速晚高峰·日本"],
            "【IPLC】专线-英国01": ["♻️ IPLC·其他地区"],
        }
        for node, expected in cases.items():
            with self.subTest(node=node):
                self.assertEqual(self.matching_groups(node), expected)

    def test_multiplier_rename_keeps_the_same_smart_group(self):
        names = [
            "【V5专属】专线-香港01 X1",
            "【V5专属】专线-香港01 X2",
            "【V5专属】专线-香港01×3",
            "【V5专属】专线-香港01",
        ]
        for node in names:
            with self.subTest(node=node):
                self.assertEqual(self.matching_groups(node), ["♻️ V5专属·香港"])

    def test_adaptive_group_matches_normal_nodes_only(self):
        adaptive = next(group for group in self.groups if group.name == generator.ADAPTIVE_GROUP_NAME)
        self.assertRegex("【V5专属】专线-香港01 X2", adaptive.pattern)
        self.assertNotRegex("【V5专属】专线-香港05 X2（家宽）", adaptive.pattern)
        self.assertNotRegex("【IPLC】专线-香港01-IPV6", adaptive.pattern)
        self.assertNotRegex("【V5专属】专线 美国02 X2-测试", adaptive.pattern)

    def test_every_normal_ruleset_exposes_each_auto_strategy(self):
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
