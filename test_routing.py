import re
import unittest
from pathlib import Path

import custom_proxy_group as gen
from audit_nodes import audit


class RoutingTests(unittest.TestCase):
    def test_slack_selector(self):
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        prefix = "ruleset=💬 Slack,"
        rules = [row[len(prefix):] for row in text.splitlines() if row.startswith(prefix)]
        domains = ("slack.com", "slack-edge.com", "slack-imgs.com",
                   "slack-files.com", "slack-msgs.com", "slackb.com")
        self.assertEqual(len(rules), 1)
        self.assertTrue(rules[0].endswith("/Slack.list"))
        self.assertEqual(Path("Slack.list").read_text().splitlines(),
                         ["DOMAIN-SUFFIX," + domain for domain in domains])
        self.assertLess(text.rindex(prefix), text.index("/UnBan.list"))
        group, = [row for row in text.splitlines() if row.startswith("custom_proxy_group=💬 Slack`")]
        _, kind, fixed, others, *choices = group.split("`")
        self.assertEqual(kind, "select")
        self.assertRegex("【IPLC】专线-日本07-new1", fixed)
        self.assertNotRegex("【IPLC】专线-日本07-new1", others)
        self.assertRegex("【IPLC】专线-日本05", others)
        self.assertEqual(choices[0], "[]🇯🇵 日本 · 1x")
        self.assertLess(choices.index("[]🇸🇬 新加坡 · 1x"), choices.index("[]🇭🇰 香港 · 1x"))

    def test_gakumas_selector(self):
        self.check_japan_selector("🎮 学园偶像大师", "DOMAIN-SUFFIX,game-gakuen-idolmaster.jp")

    def test_unity_download_selector(self):
        self.check_japan_selector("📦 Unity 下载", "DOMAIN,download.unity3d.com")
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        self.assertLess(text.index("[]DOMAIN,download.unity3d.com"), text.index("/DownloadDirect.list"))

    def check_japan_selector(self, name, rule):
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        rules = [line for line in text.splitlines() if line.startswith(f"ruleset={name},")]
        self.assertEqual(rules, [f"ruleset={name},[]{rule}"])
        self.assertLess(text.index(rules[0]), text.index("/UnBan.list"))
        group, = [line for line in text.splitlines()
                  if line.startswith(f"custom_proxy_group={name}`")]
        _, kind, *choices, pattern = group.split("`")
        self.assertEqual(kind, "select")
        self.assertEqual(choices[:2], ["[]🇯🇵 日本 · 1x", "[]🇯🇵 日本 · 2x"])
        self.assertIn("[]🚀 节点选择", choices)
        self.assertIn("[]DIRECT", choices)
        self.assertTrue(all(choice.startswith("[]") for choice in choices))
        self.assertRegex("【IPLC】专线-日本02", pattern)
        self.assertRegex("【V5专属】沪-日09 X2", pattern)
        for node in ("香港14", "日本01-IPV6", "日本03-家宽", "日本04-测试"):
            self.assertNotRegex("【IPLC】专线-" + node, pattern)

    def test_blue_archive_login(self):
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        prefix = "ruleset=🎮 Blue Archive 国际服,[]"
        rules = [line.removeprefix(prefix) for line in text.splitlines()
                 if line.startswith(prefix)]
        self.assertEqual(set(rules), {
            "DOMAIN,config.na.nexon.com", "DOMAIN,public.api.nexon.com",
            "DOMAIN,platform.gamescale.nexon.com", "DOMAIN-SUFFIX,ngs.nexon.com",
            "DOMAIN,toy.log.nexon.io", "DOMAIN,nxm-tw-bagl.nexon.com",
        })
        self.assertLess(text.rindex(prefix), text.index("/UnBan.list"))

    def test_steam_login_scope(self):
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        prefix = "ruleset=🎮 Steam 登录,[]"
        self.assertEqual([line.removeprefix(prefix) for line in text.splitlines()
                          if line.startswith(prefix)], [
            "DOMAIN-SUFFIX,steamserver.net", "DOMAIN,api.steampowered.com",
            "DOMAIN,login.steampowered.com",
        ])
        self.assertLess(text.rindex(prefix), text.index("/SteamCN.list"))
        self.assertLess(text.index("[]DOMAIN-SUFFIX,steamcontent.com"), text.index(prefix))

    def test_fixed_login_nodes(self):
        text = Path("pref_generated.ini").read_text(encoding="utf-8")
        jp = next(line for line in text.splitlines()
                  if line.startswith("custom_proxy_group=🎮 Blue Archive 日服`"))
        _, kind, first, others, *_ = jp.split("`")
        self.assertEqual(kind, "select")
        self.assertRegex("【IPLC】专线-日本07-new1", first)
        self.assertRegex("【IPLC】专线-日本02", others)
        self.assertNotRegex("【IPLC】专线-台湾05-new1", others)
        self.assertNotRegex("【IPLC】专线-日本01-IPV6", others)
        for name in ("🎮 Blue Archive 国际服", "🎮 Steam 登录"):
            group = next(line for line in text.splitlines()
                         if line.startswith(f"custom_proxy_group={name}`"))
            self.check_fixed_node(group)

    def check_fixed_node(self, group):
        _, kind, first, others, *_ = group.split("`")
        self.assertEqual(kind, "select")
        node = "【IPLC】专线-台湾05-new1"
        self.assertRegex(node, first)
        self.assertNotRegex(node, others)
        self.assertRegex("【IPLC】专线-台湾04", others)
        self.assertNotRegex("【IPLC】专线-香港14", others)

    def test_new_routes(self):
        for node, expected in [
            ("【V5专属】沪日-日本09 X2（家宽）-new1", "V5专属·日本·家宽 · 2x"),
            ("【极速晚高峰2】台湾01×2-new1", "极速晚高峰·台湾 · 2x"),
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
        self.assertIn("🚀 节点选择`select`[]🇭🇰 香港 · 1x", text)
        self.assertIn("✔ ZJU内网`select`[]DIRECT", text)
        self.assertIn("💬 Ai平台`select`[]🚀 节点选择`[]🇺🇸 美国", text)

    def test_generated_file_is_current(self):
        source = Path("pref.ini").read_text()
        result = gen.replace_group_section(source, gen.build_group_section(source))
        self.assertEqual(gen.rewrite_github_raw_urls(result), Path("pref_generated.ini").read_text())
