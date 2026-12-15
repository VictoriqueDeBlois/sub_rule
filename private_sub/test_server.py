import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from io import BytesIO
from urllib.parse import urlencode, parse_qs, urlsplit

import yaml
import server


class PrivateTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "proxy-groups": [{"name": server.AI, "type": "select", "proxies": ["US"]}],
            "rules": ["RULE-SET,AI," + server.AI],
            "proxy-providers": {"airport": {"type": "http"}},
        }
        self.proxy = {"name": server.NODE}

    def test_preserve_airport(self):
        result = server.merge(self.config, self.proxy)
        self.assertEqual(result["proxy-groups"][1]["proxies"], [server.GROUP, "US"])
        self.assertEqual(result["proxy-groups"][0]["proxies"], [server.NODE])
        self.assertIn("airport", result["proxy-providers"])
        with self.assertRaises(ValueError):
            server.merge(result, self.proxy)

    def test_unsafe_groups(self):
        for group in ({"name": "all", "include-all": True},
                      {"name": "other", "include-all-proxies": True},
                      {"name": server.NODE}):
            self.config["proxy-groups"].append(group)
            with self.assertRaises(ValueError):
                server.merge(self.config, self.proxy)
            self.config["proxy-groups"].pop()
        self.config["rules"] = []
        with self.assertRaises(ValueError):
            server.merge(self.config, self.proxy)

    @patch("server.node")
    @patch("server.download")
    def test_mirror(self, download, node):
        node.return_value = self.proxy
        download.side_effect = [
            HTTPError("", 400, "", {}, BytesIO(b"External configuration error")),
            yaml.safe_dump(self.config).encode(),
        ]
        query = dict(target="clash", url="https://example.org/one?a=b&c=d",
                     config=server.RAW, emoji="true")
        server.convert(urlencode(query), "client")
        params = parse_qs(urlsplit(download.call_args.args[0]).query)
        self.assertEqual(params, {k: [v] for k, v in dict(query, config=server.MIRROR).items()})
