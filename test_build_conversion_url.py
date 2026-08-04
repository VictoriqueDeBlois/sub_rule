import io
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import build_conversion_url as tool


OUTER_CONFIG = """
port: 7890
proxy-providers:
  duola-provider:
    type: http
    url: 'https://provider.example/sub?token=secret&mode=clash'
    interval: 3600
    health-check:
      enable: true
      url: https://www.gstatic.com/generate_204
proxy-groups:
  - name: supplier-group
    use:
      - duola-provider
rules:
  - MATCH,supplier-group
"""

NODE_CONFIG = """
mixed-port: 7890
proxies:
  - {name: node-1, type: ss, server: example.test, port: 443}
proxy-groups: []
rules: []
"""


class ProviderParserTests(unittest.TestCase):
    def test_extracts_block_provider_without_exposing_other_sections(self):
        providers = tool.extract_proxy_providers(OUTER_CONFIG)
        self.assertEqual(
            providers,
            [
                tool.Provider(
                    "duola-provider",
                    "https://provider.example/sub?token=secret&mode=clash",
                )
            ],
        )

    def test_inline_proxies_detection_only_matches_top_level(self):
        self.assertFalse(tool.has_inline_proxies(OUTER_CONFIG))
        self.assertTrue(tool.has_inline_proxies(NODE_CONFIG))
        self.assertFalse(tool.has_inline_proxies("  proxies:\n    - nested"))

    def test_resolves_provider_until_direct_node_source(self):
        documents = {
            "https://supplier.example/outer": OUTER_CONFIG,
            "https://provider.example/sub?token=secret&mode=clash": NODE_CONFIG,
        }
        visited = []

        def fetcher(url):
            visited.append(url)
            return documents[url]

        result = tool.resolve_node_source(
            "https://supplier.example/outer", fetcher=fetcher
        )
        self.assertEqual(result.source_url, visited[-1])
        self.assertEqual(result.provider_depth, 1)
        self.assertEqual(result.selected_providers, ("duola-provider",))

    def test_multiple_providers_require_explicit_name(self):
        outer = OUTER_CONFIG.replace(
            "proxy-groups:",
            "  backup:\n    url: https://backup.example/sub\nproxy-groups:",
        )
        with self.assertRaisesRegex(tool.ConversionUrlError, "--provider"):
            tool.resolve_node_source(
                "https://supplier.example/outer",
                fetcher=lambda _: outer,
            )


class ConversionUrlTests(unittest.TestCase):
    def test_defaults_use_self_hosted_converter_and_github_raw_config(self):
        self.assertEqual(
            tool.DEFAULT_CONVERTER,
            "https://sub.graywolf.top/sub",
        )
        self.assertEqual(
            tool.DEFAULT_CONFIG,
            "https://raw.githubusercontent.com/VictoriqueDeBlois/"
            "sub_rule/refs/heads/master/pref_generated.ini",
        )

    def test_build_url_encodes_nested_subscription_as_one_parameter(self):
        source = "https://provider.example/sub?token=a+b&mode=clash"
        result = tool.build_conversion_url(
            source,
            converter_url="https://converter.example/sub?emoji=true",
            config_url="https://raw.example/pref_generated.ini",
        )
        parsed = urlsplit(result)
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc, "converter.example")
        self.assertEqual(query["url"], [source])
        self.assertEqual(query["config"], ["https://raw.example/pref_generated.ini"])
        self.assertEqual(query["target"], ["clash"])
        self.assertEqual(query["emoji"], ["true"])

    def test_main_can_write_url_without_printing_secret_to_stderr(self):
        with TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "conversion-url.txt"
            stderr = io.StringIO()
            with (
                patch.object(
                    tool,
                    "resolve_node_source",
                    return_value=tool.ResolveResult(
                        "https://provider.example/sub?token=secret",
                        1,
                        ("duola-provider",),
                    ),
                ),
                redirect_stderr(stderr),
            ):
                exit_code = tool.main(
                    [
                        "--subscription-url",
                        "https://supplier.example/outer?token=outer-secret",
                        "--output",
                        str(output),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("token%3Dsecret", output.read_text(encoding="utf-8"))
            self.assertNotIn("secret", stderr.getvalue())

    def test_download_error_does_not_include_subscription_url(self):
        secret_url = "https://supplier.example/sub?token=do-not-leak"
        with patch.object(
            tool,
            "urlopen",
            side_effect=tool.URLError("connection refused"),
        ):
            with self.assertRaises(tool.ConversionUrlError) as context:
                tool.fetch_config(secret_url)
        self.assertNotIn("do-not-leak", str(context.exception))


if __name__ == "__main__":
    unittest.main()
