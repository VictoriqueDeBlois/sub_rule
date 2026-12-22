import unittest
from pathlib import Path

from audit_rules import audit, covers, expand

CONFIG = Path("pref_generated.ini")
SNAPSHOT = Path(".venv/rules")


def first(rows, domain, process=""):
    for kind, value, policy, _ in rows:
        if covers(kind, value, "DOMAIN", domain) or (
            kind == "PROCESS-NAME" and value == process.lower()
        ):
            return policy
    return None


class DownloadTests(unittest.TestCase):
    def test_inline_routes(self):
        rows = []
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            if line.startswith("ruleset=") and ",[]DOMAIN" in line:
                policy, kind, value = line[8:].split(",")
                rows.append((kind[2:], value, policy, "inline"))
        for host, expected in [
            ("download.unity3d.com", "📦 Unity 下载"),
            ("download.unitychina.cn", None),
            ("cdn.download.unity3d.com", None),
            ("download.unity3d.com.example.org", None),
            ("unity3d.com", None),
            ("packages.unity.com", None),
            ("services.api.unity.com", None),
            ("dl.google.com", None),
            ("prod-clientpatch.bluearchiveyostar.com", "DIRECT"),
            ("prod-gateway.bluearchiveyostar.com", "🎮 Blue Archive 日服"),
            ("prod-game.bluearchiveyostar.com", "🎮 Blue Archive 日服"),
            ("jp-sdk-api.yostarplat.com", "🎮 Blue Archive 日服"),
            ("public.api.nexon.com", "🎮 Blue Archive 国际服"),
            ("cmp1-tyo3.steamserver.net", "🎮 Steam 登录"),
            ("api.game-gakuen-idolmaster.jp", "🎮 学园偶像大师"),
            ("api.asset.game-gakuen-idolmaster.jp", "🎮 学园偶像大师"),
            ("game-gakuen-idolmaster.jp", "🎮 学园偶像大师"),
            ("game-gakuen-idolmaster.jp.example.org", None),
            ("othergame-gakuen-idolmaster.jp", None),
            ("idolmaster-official.jp", None),
            ("bandainamcoid.com", None),
            ("prod-clientpatch.bluearchiveyostar.com.example.org", None),
        ]:
            with self.subTest(host=host):
                self.assertEqual(first(rows, host), expected)

    def test_coverage(self):
        rows = [
            ("DOMAIN-SUFFIX", "example.org", "A", "a"),
            ("DOMAIN", "cdn.example.org", "B", "b"),
            ("DOMAIN", "otherexample.org", "C", "c"),
            ("DOMAIN-SUFFIX", "example.org", "D", "d"),
            ("IP-CIDR", "10.0.0.0/8", "A", "a"),
            ("IP-CIDR", "10.1.0.0/16", "B", "b"),
        ]
        self.assertEqual([i[0] for i in audit(rows)], ["covered", "duplicate", "covered"])

    def test_direct_scope(self):
        text = CONFIG.read_text()
        self.assertNotIn("custom_proxy_group=DIRECT`", text)
        self.assertNotIn("StarCraftII.list", text)
        self.assertLess(text.index("DownloadDirect.list"), text.index("UnBan.list"))
        self.assertLess(text.index("Netflix.list"), text.index("Microsoft.list"))
        self.assertLess(text.index("DownloadProcesses.list"), text.index("ProxyGFWlist.list"))
        self.assertLessEqual(text.count("ruleset="), 64)
        for rule in ("DOMAIN-SUFFIX,steamcontent.com", "DOMAIN,steampipe.akamaized.net",
                     "DOMAIN-SUFFIX,cdn.blizzard.com", "DOMAIN,blzddist1-a.akamaihd.net",
                     "DOMAIN-SUFFIX,dl.playstation.net",
                     "DOMAIN-SUFFIX,d4c.nintendo.net"):
            self.assertIn("ruleset=DIRECT,[]"+rule+"\n", text)
        mirrors = Path("DownloadDirect.list").read_text().splitlines()
        self.assertIn("DOMAIN,blzddist2-a.akamaihd.net", mirrors)
        self.assertIn("DOMAIN,origin-a.akamaihd.net", mirrors)
        self.assertNotIn("URL-REGEX", Path("DownloadProcesses.list").read_text())

    @unittest.skipUnless((SNAPSHOT / "Steam.list").exists(), "needs public rules snapshot")
    def test_first_hit(self):
        rows = list(expand(CONFIG, SNAPSHOT))
        cases = {
            "DIRECT": """prod-clientpatch.bluearchiveyostar.com cache1.steamcontent.com steampipe.akamaized.net
                dl.steam.ksyna.com cdn-ali.content.steamchina.com steamusercontent-a.akamaihd.net
                us.cdn.blizzard.com dist.blizzard.com blzddist1-a.akamaihd.net blzddist2-a.akamaihd.net
                blzddistkr1-a.akamaihd.net pdl.wow.battlenet.com.cn
                gs2.ww.prod.dl.playstation.net gst.prod.dl.playstation.net
                gs2.ww.prod.dl.playstation.net.edgesuite.net
                atum.hac.lp1.d4c.nintendo.net atumn.hac.p01.d4c.nintendo.net
                download.epicgames.com epicgames-download1.akamaized.net origin-a.akamaihd.net
                assets1.xboxlive.com tlu.dl.delivery.mp.microsoft.com swcdn.apple.com""",
            "📦 Unity 下载": "download.unity3d.com",
            "🎮 游戏平台": """store.steampowered.com steamcommunity.com store.playstation.com
                auth.api.sonyentertainmentnetwork.com accounts.nintendo.com
                eShop.nintendo.net account-public-service-prod.ol.epicgames.com""",
            "🎮 Steam 登录": "cmp1-tyo3.steamserver.net api.steampowered.com login.steampowered.com",
            "🎮 Blue Archive 国际服": "public.api.nexon.com nxm-tw-bagl.nexon.com x-init.ngs.nexon.com",
            "🎮 Blue Archive 日服": "prod-gateway.bluearchiveyostar.com prod-game.bluearchiveyostar.com jp-sdk-api.yostarplat.com",
            "🎮 学园偶像大师": "api.game-gakuen-idolmaster.jp api.asset.game-gakuen-idolmaster.jp",
            "🎮 暴雪": "account.battle.net us.battle.net",
            "🎥 奈飞视频": "netflix.com.edgesuite.net",
            "💬 Ai平台": "copilot.microsoft.com chatgpt.com",
            "🎯 全球直连": "rvpn.zju.edu.cn dl.google.com",
            "✔ ZJU内网": "www.zju.edu.cn",
            "📹 油管视频": "www.youtube.com",
            "Ⓜ️ 微软云盘": "onedrive.com",
        }
        for expected, hosts in cases.items():
            for host in hosts.lower().split():
                with self.subTest(host=host):
                    self.assertEqual(first(rows, host), expected)
        for host in ("other.akamaized.net", "example.cloudfront.net",
                     "steamcontent.com.example.org", "random.edgesuite.net"):
            self.assertNotEqual(first(rows, host), "DIRECT")
        for process in ("Transmission", "aria2c", "qbittorrent.exe"):
            self.assertEqual(first(rows, "github.com", process), "DIRECT")
            self.assertEqual(first(rows, "download.unity3d.com", process), "📦 Unity 下载")
        self.assertEqual(first(rows, "github.com"), "🚀 节点选择")
