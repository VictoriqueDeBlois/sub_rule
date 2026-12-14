import re
import unittest
from pathlib import Path

import custom_proxy_group as gen


class RegionRateTests(unittest.TestCase):
    def test_pairs_match_across_families(self):
        pairs = [g for g in gen.build_auto_groups() if not g.family and g.region]
        self.assertEqual(len(pairs), 12)
        for name, expected in [
            ("【IPLC】专线-日本01", ["🇯🇵 日本 · 1x"]),
            ("【IPLC】专线-日本01 X2", ["🇯🇵 日本 · 2x"]),
            ("【极速晚高峰2】日本01×2", ["🇯🇵 日本 · 2x"]),
            ("【V5专属】沪日-日本02 x2", ["🇯🇵 日本 · 2x"]),
            ("【V5专属】沪日-美国01 X1", ["🇺🇸 美国 · 1x"]),
            ("【V5专属】沪日-美国01 X2（家宽）", []),
            ("【IPLC】专线-日本02-IPV6", []),
            ("【V5专属】沪日-日本02 X2-测试", []),
            ("【IPLC】专线-日本01 X3", []),
        ]:
            with self.subTest(node=name):
                self.assertEqual([g.name for g in pairs if re.search(g.pattern, name)], expected)

    def test_independent_business_choices(self):
        text = Path("pref_generated.ini").read_text()
        groups = {}
        for line in text.splitlines():
            if line.startswith("custom_proxy_group="):
                name, *options = line.split("=", 1)[1].split("`")
                groups[name] = options
        self.assertNotIn("🇯🇵 日本", groups)
        self.assertEqual(groups["🌍 其他地区"][0], "select")
        for name in ("🇯🇵 日本 · 1x", "🇯🇵 日本 · 2x", "💰 1x节点", "🚀 2x节点"):
            self.assertEqual(groups[name][0], "url-test")
            self.assertTrue(groups[name][1].startswith("^"))
            for business in gen.parse_ruleset_names(text):
                if business not in {"🎯 全球直连", "🛑 广告拦截", "🍃 应用净化"}:
                    self.assertEqual(groups[business].count("[]" + name), 1, business)
