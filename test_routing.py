import re
import unittest
from pathlib import Path

import custom_proxy_group as gen
from audit_nodes import audit


class RoutingTests(unittest.TestCase):
    def test_new_routes(self):
        for node, expected in [
            ("【V5专属】沪日-日本09 X2（家宽）-new1", "V5专属·日本·家宽"),
            ("【V5专属】广日-加拿大01-家宽 X2", "V5专属·其他地区·家宽"),
            ("【极速晚高峰2】台湾01×2-new1", "极速晚高峰·台湾"),
        ]:
            matches = [g.name for g in gen.build_auto_groups()
                       if g.family and re.search(g.pattern, node)]
            self.assertEqual(matches, ["♻️ " + expected])

    def test_entrances_and_notices(self):
        lines, _ = gen.build_coarse_groups(gen.build_auto_groups())
        patterns = [line.split("`")[-1] for line in lines if "入口`" in line]
        for route, expected in [("沪港-台湾", [True, False]), ("广日-美国", [False, True])]:
            self.assertEqual([bool(re.search(p, "【V5专属】"+route+"01 X2"))
                              for p in patterns], expected)
        for title in ["V5专线-广州入口", "V5专线-上海入口", "不显示节点换客户端.看官网"]:
            self.assertFalse(any(re.search(g.pattern, title) for g in gen.build_auto_groups()))

    def test_rate_precedence(self):
        for suffix, expected in [("", ["1x"]), (" X2", ["2x"]), ("×1.5", []), ("X20", [])]:
            hits = [k for k, v in gen.rate_patterns().items()
                    if re.search(v, "【IPLC】专线-香港01" + suffix)]
            self.assertEqual(hits, expected)
        _, errors = audit([{"name": "【IPLC】专线-日本01", "rate": 2}])
        self.assertTrue(errors)

    def test_rule_precedence_and_defaults(self):
        text = Path("pref_generated.ini").read_text()
        for specific, broad in [("AI", "Bing"), ("AI", "GoogleCN"), ("OneDrive", "Microsoft"),
                                ("SteamCN", "Steam"), ("E-Hentai", "ProxyMedia"),
                                ("YouTube", "ProxyGFWlist"), ("ZJU-Rule", "ZJU")]:
            self.assertLess(text.index("/"+specific+".list"), text.index("/"+broad+".list"))
        rules = [row for row in text.splitlines() if row.startswith("ruleset=")]
        self.assertTrue(rules[-2].endswith("[]GEOIP,CN"))
        self.assertTrue(rules[-1].endswith("[]FINAL"))
        self.assertIn("🚀 节点选择`select`[]♻️ IPLC·香港", text)
        self.assertIn("✔ ZJU内网`select`[]DIRECT", text)
        self.assertIn("💬 Ai平台`select`[]🚀 节点选择`[]🇺🇸 美国", text)

    def test_generated_file_is_current(self):
        source = Path("pref.ini").read_text()
        result = gen.replace_group_section(source, gen.build_group_section(source))
        self.assertEqual(gen.rewrite_github_raw_urls(result), Path("pref_generated.ini").read_text())
