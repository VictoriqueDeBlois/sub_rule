#!/usr/bin/env python3
"""展开 Clash proxy-provider，并生成 Subconverter 转换 URL。

供应商有时返回一个只包含 ``proxy-providers`` 的外层 Clash 配置。Subconverter
不会自动读取 provider 中的实际节点，因此按节点名生成的策略组和自定义规则不会
生效。本工具会逐层读取 provider，找到真正包含 ``proxies`` 的订阅 URL，再生成
引用本项目 ``pref_generated.ini`` 的转换地址。
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen


DEFAULT_CONVERTER = "https://sub.graywolf.top/sub"
DEFAULT_CONFIG = (
    "https://raw.githubusercontent.com/VictoriqueDeBlois/"
    "sub_rule/refs/heads/master/pref_generated.ini"
)
DEFAULT_USER_AGENT = "clash.meta/1.19.20"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024


class ConversionUrlError(ValueError):
    """可安全展示给用户的错误，不包含订阅 URL。"""


@dataclass(frozen=True)
class Provider:
    name: str
    url: str


@dataclass(frozen=True)
class ResolveResult:
    source_url: str
    provider_depth: int
    selected_providers: tuple[str, ...]


def _leading_spaces(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _yaml_scalar(value: str) -> str:
    """解析 provider 名称和 URL 所需的简单 YAML 标量。"""

    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) >= 2 and value[0] == value[-1] == '"':
        # URL 通常不含 YAML 转义；这里只处理常见的引号和反斜杠。
        return value[1:-1].replace(r"\"", '"').replace(r"\\", "\\")
    return value


def has_inline_proxies(config_text: str) -> bool:
    """判断 Clash 配置是否直接包含顶层 proxies 字段。"""

    return re.search(r"(?m)^proxies\s*:", config_text) is not None


def extract_proxy_providers(config_text: str) -> list[Provider]:
    """从块状 YAML 的顶层 proxy-providers 中提取 provider 名称和 URL。

    不引入 YAML 依赖，是为了让工具可直接在干净的 Python 环境运行。供应商常见的
    ``proxy-providers -> 名称 -> url`` 块状结构均可识别；遇到不支持的内联结构时
    会给出明确错误，而不会猜测或输出可能含密钥的原文。
    """

    lines = config_text.splitlines()
    section_index: int | None = None
    section_indent = 0
    for index, line in enumerate(lines):
        if re.match(r"^proxy-providers\s*:\s*(?:#.*)?$", line):
            section_index = index
            section_indent = _leading_spaces(line)
            break

    if section_index is None:
        return []

    providers: list[Provider] = []
    current_name: str | None = None
    current_indent: int | None = None
    current_property_indent: int | None = None
    resolved_names: set[str] = set()

    for line in lines[section_index + 1 :]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent = _leading_spaces(line)
        if indent <= section_indent:
            break

        name_match = re.match(r"^\s*([^:#][^:]*)\s*:\s*(?:#.*)?$", line)
        if name_match and (
            current_indent is None or indent <= current_indent
        ):
            current_name = _yaml_scalar(name_match.group(1))
            current_indent = indent
            current_property_indent = None
            continue

        if current_name is not None and current_indent is not None:
            if current_property_indent is None or indent < current_property_indent:
                current_property_indent = indent

        url_match = re.match(r"^\s*url\s*:\s*(.+?)\s*$", line)
        if (
            url_match
            and current_name is not None
            and current_indent is not None
            and indent > current_indent
            and indent == current_property_indent
            and current_name not in resolved_names
        ):
            provider_url = _yaml_scalar(url_match.group(1))
            _validate_http_url(provider_url, "provider")
            providers.append(Provider(current_name, provider_url))
            # health-check 下也可能存在 url；只接受 provider 的直属 url 属性。
            resolved_names.add(current_name)

    return providers


def _validate_http_url(url: str, label: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConversionUrlError(f"{label} 不是有效的 HTTP(S) URL")


def fetch_config(
    url: str,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: float = 20,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> str:
    """下载订阅配置；所有异常均脱敏，避免在终端泄露订阅 URL。"""

    _validate_http_url(url, "订阅地址")
    request = Request(url, headers={"User-Agent": user_agent, "Accept": "*/*"})
    try:
        with urlopen(request, timeout=timeout) as response:
            content = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise ConversionUrlError(f"下载订阅失败（HTTP {exc.code}）") from None
    except URLError as exc:
        reason = type(exc.reason).__name__
        raise ConversionUrlError(f"下载订阅失败（网络错误：{reason}）") from None
    except TimeoutError:
        raise ConversionUrlError("下载订阅超时") from None

    if len(content) > max_bytes:
        raise ConversionUrlError(f"订阅内容超过 {max_bytes // 1024 // 1024} MiB 限制")
    return content.decode("utf-8-sig", errors="replace")


def _select_provider(
    providers: Sequence[Provider],
    requested_name: str | None,
    depth: int,
) -> Provider:
    if not providers:
        raise ConversionUrlError(
            f"第 {depth} 层既没有顶层 proxies，也没有可识别的 proxy-provider URL"
        )

    if requested_name is not None:
        matches = [provider for provider in providers if provider.name == requested_name]
        if not matches:
            names = "、".join(provider.name for provider in providers)
            raise ConversionUrlError(
                f"找不到 provider {requested_name!r}；可选名称：{names}"
            )
        return matches[0]

    if len(providers) > 1:
        names = "、".join(provider.name for provider in providers)
        raise ConversionUrlError(
            f"第 {depth} 层存在多个 provider，请使用 --provider 指定：{names}"
        )
    return providers[0]


def resolve_node_source(
    outer_url: str,
    *,
    provider_name: str | None = None,
    max_depth: int = 3,
    fetcher: Callable[[str], str] = fetch_config,
) -> ResolveResult:
    """逐层展开 provider，返回真正包含 proxies 的源 URL。"""

    if max_depth < 0:
        raise ConversionUrlError("max_depth 不能小于 0")

    current_url = outer_url
    selected_names: list[str] = []
    for depth in range(max_depth + 1):
        config_text = fetcher(current_url)
        if has_inline_proxies(config_text):
            return ResolveResult(current_url, depth, tuple(selected_names))

        if depth == max_depth:
            raise ConversionUrlError(
                f"展开到最大深度 {max_depth} 后仍未找到顶层 proxies"
            )

        providers = extract_proxy_providers(config_text)
        # --provider 只用于第一层；更深层如有多个 provider，要求用户明确调整源。
        selected = _select_provider(
            providers,
            provider_name if depth == 0 else None,
            depth,
        )
        selected_names.append(selected.name)
        current_url = selected.url

    raise AssertionError("unreachable")


def build_conversion_url(
    source_url: str,
    *,
    converter_url: str = DEFAULT_CONVERTER,
    config_url: str = DEFAULT_CONFIG,
    target: str = "clash",
) -> str:
    """构造转换 URL，并保留转换服务地址原有的无关查询参数。"""

    _validate_http_url(source_url, "节点源")
    _validate_http_url(converter_url, "转换服务")
    _validate_http_url(config_url, "自定义配置")

    parsed = urlsplit(converter_url)
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in {"target", "url", "config"}
    ]
    query.extend(
        (("target", target), ("url", source_url), ("config", config_url))
    )
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )


def _read_outer_url(args: argparse.Namespace) -> str:
    if args.subscription_url:
        return args.subscription_url.strip()
    if args.subscription_file:
        return args.subscription_file.read_text(encoding="utf-8-sig").strip()
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    return getpass.getpass("请输入供应商外层订阅 URL（输入不会回显）：").strip()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--subscription-url",
        help="供应商外层订阅 URL；会进入命令历史，建议改用交互输入",
    )
    source.add_argument(
        "--subscription-file",
        type=Path,
        help="从 UTF-8 文件读取外层订阅 URL",
    )
    parser.add_argument("--provider", help="外层存在多个 provider 时指定名称")
    parser.add_argument("--converter", default=DEFAULT_CONVERTER, help="转换服务地址")
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="Subconverter 配置地址")
    parser.add_argument("--target", default="clash", help="Subconverter target 参数")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--output", type=Path, help="将最终 URL 写入 UTF-8 文件")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    args = parse_args(argv)
    try:
        outer_url = _read_outer_url(args)
        _validate_http_url(outer_url, "外层订阅地址")

        def configured_fetcher(url: str) -> str:
            return fetch_config(
                url,
                user_agent=args.user_agent,
                timeout=args.timeout,
            )

        result = resolve_node_source(
            outer_url,
            provider_name=args.provider,
            max_depth=args.max_depth,
            fetcher=configured_fetcher,
        )
        conversion_url = build_conversion_url(
            result.source_url,
            converter_url=args.converter,
            config_url=args.config,
            target=args.target,
        )
    except (ConversionUrlError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    print(f"已展开 provider 层数：{result.provider_depth}", file=sys.stderr)
    if result.selected_providers:
        print(
            "选择的 provider：" + " -> ".join(result.selected_providers),
            file=sys.stderr,
        )

    if args.output:
        args.output.write_text(conversion_url + "\n", encoding="utf-8", newline="")
        print(f"转换 URL 已写入：{args.output}", file=sys.stderr)
    else:
        print(conversion_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
