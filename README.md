# Clash 订阅转换配置生成器

本项目为 Subconverter 生成 Clash 规则组配置，并按照供应商节点名称中的线路、
地区、家宽、IPv6 等属性重新分组。

## 生成分组配置

```powershell
python custom_proxy_group.py
```

默认读取 `pref.ini`，生成可供 Subconverter 使用的 `pref_generated.ini`。

## 展开供应商 proxy-provider

如果供应商外层订阅只有 `proxy-providers:`，没有顶层 `proxies:`，Subconverter
无法看到实际节点名，会保留供应商原始策略组和规则。运行：

```powershell
python build_conversion_url.py
```

根据提示粘贴供应商外层订阅 URL。输入不会回显；工具会：

1. 下载外层 Clash 配置；
2. 自动提取并验证下一级 provider；
3. 继续展开，直到找到包含顶层 `proxies:` 的节点源；
4. 输出引用 `pref_generated.ini` 的完整转换 URL。

将输出的 URL 填入 OpenClash 的配置订阅即可。工具只读取订阅，不会修改路由器。

默认使用自建服务：

- 转换后端：`https://sub.graywolf.top/sub`
- 配置文件：`https://raw.githubusercontent.com/VictoriqueDeBlois/sub_rule/refs/heads/master/pref_generated.ini`

`sub.graywolf.top` 的根路径仍为原有 SubWeb；`/sub`、`/version` 和 `/inspect`
由 SubConverter-Extended 提供。SubWeb 首页也默认使用该后端，并保留 GitHub Raw
形式的远程配置地址。

外层存在多个 provider 时，先查看错误消息列出的名称，再指定需要的 provider：

```powershell
python build_conversion_url.py --provider "provider-name"
```

也可以把结果写入指定文件：

```powershell
python build_conversion_url.py --output "$env:TEMP\clash-conversion-url.txt"
```

转换 URL 内含订阅凭据。不要把输出文件放入仓库、提交到 Git，或发到公开聊天中。

服务器无法稳定访问 `raw.githubusercontent.com`。生成器会自动把输出文件中的
GitHub Raw 规则地址改写为 `testingcf.jsdelivr.net`，避免首次转换因规则集下载超时。

## 测试

```powershell
python -m unittest -v
```

## Mihomo 分流与节点核对

使用 Python 3.12 或更新版本，无第三方依赖。macOS 下在仓库根目录运行

```sh
python3 -m venv .venv
.venv/bin/python custom_proxy_group.py
.venv/bin/python -m unittest -q
.venv/bin/python audit_nodes.py "../节点 json.textClipping"
```

`pref.ini` 是模板，原来的手写组已清理。订阅转换请指定 `pref_generated.ini`。
默认转换 URL 指向 GitHub master，只有发布后才会读取本地改动。使用自建转换器时可通过
`--config` 指定转换器能访问的配置地址。转换服务会收到订阅 URL，请选择可信服务。

### 默认策略

- 新配置的总入口首选 IPLC 香港自动测速，当前样本为 1 倍计费。原先默认直连。
  已有客户端可能保留之前的手动选择。自动组按线路和属性分类，供应商改价后仍可命中。
  只想选指定倍率时，可在 1x 或 2x 手动组中选择单个常规节点。
- AI 先于 GoogleCN、Bing、微软服务匹配，避免 Copilot 被 Bing 直连抢先匹配。
  默认跟随总入口，可在 AI 组独立选择美国、日本或家宽。DMM 和巴哈姆特也保留独立选择。
- 校园 VPN 例外先于浙大内网，SteamCN 先于 Steam，专用媒体规则先于综合媒体和 GFW。
  国内 IP 默认直连，其余流量由漏网之鱼组决定。
- 沪港、沪日、广港、广日表示入口，地区按出口识别。常规、家宽、IPv6 分开测速。
  加拿大家宽归入 V5 专属的其他地区家宽组。测试线路只能从总入口手动选。

### 样本与验证范围

本次清单包含 149 条常规、27 条家宽、8 条 IPv6，另有 8 条提示和分隔信息。
不按单次在线状态永久删除节点。审计支持 JSON 数组、含 data 数组的对象及 macOS
textClipping，只打印统计和异常序号。新增线路组合时更新生成器中的布局并重新生成。

## 下载与流量控制

在 Mihomo 规则模式下，主下载域名在 `pref.ini` 内联匹配内置 `DIRECT`。
额外的镜像在 `DownloadDirect.list` 中。发布时应把它、`DownloadProcesses.list`
和 `pref_generated.ini` 一起更新到同一分支，确认转换服务器能获取这两个列表。
如果使用 fork，还需要改模板里的仓库地址和转换工具的默认配置地址。

| 业务 | 直连示例 | 保留独立策略 |
| --- | --- | --- |
| Steam | steamcontent.com、SteamPipe、部分创意工坊内容、SteamCN | 商店、社区 |
| 战网 | cdn.blizzard.com、dist.blizzard.com、blzddist 分发节点 | 账号、一般战网服务 |
| PlayStation | dl.playstation.net 和指定 PSN 分发别名 | 商店、账号 |
| Switch / Switch 2 | d4c.nintendo.net | eShop、Nintendo 账号 |
| 其他 | Epic、EA、Xbox、Windows、Apple 的指定下载主机 | 各自其余服务沿用原有分流 |

首条命中生效。专用下载域名优先于平台组，游戏平台及暴雪仍默认直连。
SteamCN 也包含 cm.steampowered.com 等非下载例外。共享 CDN 只匹配选定主机。
下载进程位于专用服务之后、ProxyGFWlist 之前。进程命中会让整个连接直接使用本机出口，
包括 BT 对端可能看到真实出口 IP。需要隐藏出口时删除对应进程规则或另设优先策略。
进程识别只适用于可以获取进程信息的本机流量，不识别局域网主机上的进程。

规则无法按文件大小判断下载。全局代理、纯 IP 连接、DNS 映射缺失、上游新增 CDN
或主机未经过网关都会影响实际效果。上线后在 Mihomo 连接面板按下载速度排序，
确认大流量连接最终策略为 DIRECT。直连不可达时不会自动切换到付费代理。

域名交叉核对使用 [LANCache](https://github.com/uklans/cache-domains/tree/f7d6206)
和 [GameDownloadCN](https://github.com/blackmatrix7/ios_rule_script/blob/master/rule/Clash/Game/GameDownloadCN/GameDownloadCN.list)。

## 审计规则顺序

```sh
mkdir -p .venv/rules
grep '^ruleset=.*https' pref_generated.ini | cut -d, -f2 | grep -v '/VictoriqueDeBlois/' | xargs -P 4 -n 1 curl -fsS --max-time 30 --output-dir .venv/rules -O
.venv/bin/python audit_rules.py --details
.venv/bin/python -m unittest -v
```

审计优先使用仓库内的同名规则文件，其余读取下载快照。每个后续规则只统计一次。
duplicate 表示类型和匹配值重复，covered 表示被更早的域名后缀、关键词或 IP 网段完整覆盖。
这是静态检查，不区分 IP 规则的 no-resolve 选项，也不模拟 DNS、流量嗅探和所有部分交叉。
保留上游列表的自动更新。专用组优先于综合列表的重叠有意保留。

本次删除了完全包含于 Blizzard 的 StarCraftII 列表，调整了 Netflix 与微软共享 CDN、
Epic 登录与 UnBan 的先后顺序。旧 Download 列表中的 7 条 URL-REGEX 无法用于 Clash，
改用下载主机和进程匹配，未复制宽泛的 smtp 后缀及 aria2 关键词。
另有两个上游媒体 URL-REGEX 在 Clash 转换中会被略过，无法用域名精确区分同站路径。
本次本地 Mihomo 校验使用占位节点、地理库和模拟展开的 11,010 条规则，未连接实际订阅。
