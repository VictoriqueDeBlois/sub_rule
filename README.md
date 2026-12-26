# Clash 订阅转换配置生成器

自用设备可通过[私有订阅入口](private_sub/README.md)在转换后加入 MyVPS，或通过[自建短链](private_sub/short.md)管理多设备订阅。普通订阅不含 MyVPS。两项扩展均为可选，生成规则不需要安装服务端依赖。

本项目为 Subconverter 生成 Clash 规则组配置，并按照供应商节点名称中的线路、
地区、家宽、IPv6 等属性重新分组。

## Slack

「💬 Slack」覆盖 `slack.com` 及其子域、静态资源和文件域名。默认优先匹配
`【IPLC】专线-日本07-new1`，其次为其他常规日本节点。也可手选日本、新加坡、美国等地区组。
需要稳定出口时建议固定单个节点。切换后刷新网页并重连 Socket Mode，让新连接使用新规则。
发布前先确认转换器可获取新版 `Slack.list` 和 `DownloadDirect.list`，后者接收了原先内联的
`epicgames-download1.akamaized.net` 和 `dl.delivery.mp.microsoft.com`，以满足 64 个规则集上限。
订阅更新后，此规则对使用该配置的设备生效，不限于测试电脑。

## Unity 编辑器和模块下载

「📦 Unity 下载」精确匹配 `download.unity3d.com`，优先于下载直连和游戏平台规则。
默认使用「🇯🇵 日本 · 1x」，也可独立选择其他地区组或固定日本节点。编辑器和模块
会消耗所选线路的流量。Hub 登录、Package Manager 和 `dl.google.com` 的 Android
工具链沿用原来的规则。

经过 OpenClash 透明代理的电脑可直接重试原 Hub 安装命令，无需设置系统代理。
如果 OpenClash 在订阅前插入了 `DOMAIN-SUFFIX,unity3d.com,🎮 游戏平台`，
请在自定义规则中将这一条改为以下条件，让下载请求继续匹配订阅里的独立组。

```yaml
  - AND,((DOMAIN-SUFFIX,unity3d.com),(NOT,((DOMAIN,download.unity3d.com)))),🎮 游戏平台
```

在 Git Bash 中可用下面的命令检查两个 Windows 安装包，无需下载整个文件。

```bash
base=https://download.unity3d.com/download_unity/d6f3d73be958
curl -fsSIL -m 25 "$base/Windows64EditorInstaller/UnitySetup64-6000.7.1f1.exe"
curl -fsSIL -m 25 "$base/TargetSupportInstaller/UnitySetup-Android-Support-for-Editor-6000.7.1f1.exe"
```

这两个文件应返回 HTTP 200，长度分别为 3,878,950,480 和 1,845,133,328 字节。
若跳转到 `download.unitychina.cn` 后返回 404，在连接面板核对第一个请求的策略，
切换「📦 Unity 下载」的出口后重新请求原始链接。

## 学园偶像大师

在「🎮 学园偶像大师」中可独立选择线路，默认使用「🇯🇵 日本 · 1x」。
如果反复出现「通信エラー」，可改选「🇯🇵 日本 · 2x」或组内的单个常规日本节点。
固定节点可以避免 Smart 为新连接分配不同出口。已有连接可能仍沿用原线路，
切换后重试并在 Mihomo 连接面板核对实际出口。

规则按 `game-gakuen-idolmaster.jp` 域名后缀匹配，覆盖 MuMu 实测的游戏接口
`api.game-gakuen-idolmaster.jp` 和资源接口 `api.asset.game-gakuen-idolmaster.jp`。
两者共用同一策略，资源流量也会计入所选线路。规则适用于经过该网关的所有设备，
不按模拟器进程匹配，也不接管万代南梦宫通用账号域名。

## Steam 登录与 Blue Archive 分服策略

「🎮 Blue Archive 日服」独立选择日本节点，首选 `【IPLC】专线-日本07-new1`。
日服补丁 `prod-clientpatch.bluearchiveyostar.com` 精确匹配内置 DIRECT，优先于
`bluearchiveyostar.com` 后缀规则。其余该域名下的服务及 `jp-sdk-api.yostarplat.com`
走日服组。后者是日本区共享 SDK 接口，其他使用该接口的游戏也会命中。

「🎮 Steam 登录」单独处理 `steamserver.net` 的连接管理服务器及其他子域、
`api.steampowered.com` 和 `login.steampowered.com`。这也会影响其他游戏和
一般 Steam Web API 请求。商店主页仍走原有规则，`steamcontent.com` 下载仍直连。
可以独立手选节点，建议先与 Blue Archive 国际服使用同一个固定出口。切换后已有长连接
可能沿用原线路，在 Steam 下次重连时核对 Mihomo 连接记录。

Steam 台服登录时，在「🎮 Blue Archive 国际服」中选一个固定节点。生成器把实测可进入大厅的
`【IPLC】专线-台湾05-new1` 排在最前，其次是其他常规台湾节点。更新订阅后请核对
实际选项，客户端可能保留旧选择。使用自动组时，OpenClash 的 Smart 策略可能逐连接换节点。

规则覆盖已观察到的 Nexon 配置、认证、NGS、日志和台服网关域名，包括网关的
5000、5100 端口。其他游戏共用这些域名时也会命中。Steam 会话走上面的独立组，Steam 下载和
`ba.dn.nexoncdn.co.kr` 保留原分流。若出现 `70010006 / SteamUser() is offline`，
先确认 Steam 已重新上线，再重试登录。可在 Steam 安装目录的
`logs/connection_log.txt` 查看最近一次断线和登录响应。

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

### 按业务选择自动组

在 AI、YouTube、Netflix 等业务组里直接选择自动组。例如 AI 选「🇺🇸 美国 · 1x」，
YouTube 选「🇯🇵 日本 · 2x」，两者可以分别修改。选择「🚀 节点选择」的业务仍跟随总入口。

| 菜单示例 | 自动测速范围 |
| --- | --- |
| 🇯🇵 日本 · 1x | 仅日本 1 倍常规节点 |
| 🇯🇵 日本 · 2x | 仅日本 2 倍常规节点，可跨 V5 和晚高峰切换 |
| 💰 1x节点 | 六个主要地区的 1 倍常规节点，出口国家可能变化 |

香港、台湾、日本、韩国、新加坡、美国各提供 1x 和 2x。所有自动组都限定倍率。
「🌍 其他地区」仅手动选节点，不参与任何自动测速，包括跨地区倍率组。
常规自动组每 300 秒测速，容差 50 毫秒。节点池相同的业务共享该池测速结果。
指定倍率时以节点名为准，无倍率的 IPLC 视为 1x，极速晚高峰2 视为 2x。
转换器无法读取 XHR 的计费字段。订阅改名或倍率调整后请重新审计，缺少匹配节点时
Subconverter 可能将空组回填为 DIRECT。

### 默认策略

- 总入口首选香港 1x，目前匹配的均为 IPLC 节点。
  手动选单个常规节点或指定线路细分时，可进入 V5、IPLC 或极速晚高峰菜单。
- AI 先于 GoogleCN、Bing、微软服务匹配，避免 Copilot 被 Bing 直连抢先匹配。
  默认跟随总入口，可在 AI 组独立选择美国、日本或家宽。DMM 和巴哈姆特也保留独立选择。
- 校园 VPN 例外先于浙大内网，SteamCN 先于 Steam，专用媒体规则先于综合媒体和 GFW。
  国内 IP 默认直连，其余流量由漏网之鱼组决定。
- 沪港、沪日、广港、广日表示入口，地区按出口识别。常规、家宽、IPv6 分开测速。
  加拿大家宽可以在其他地区或家宽菜单手选。测试线路只能从总入口手动选。

### 样本与验证范围

本次清单包含 149 条常规、27 条家宽、8 条 IPv6，另有 8 条提示和分隔信息。
不按单次在线状态永久删除节点。审计支持 JSON 数组、含 data 数组的对象及 macOS
textClipping，只打印统计和异常序号。新增线路组合时更新生成器中的布局并重新生成。

## 下载与流量控制

在 Mihomo 规则模式下，下表中的下载域名通过 `pref.ini` 内联规则和下载清单匹配内置 `DIRECT`。
额外的镜像在 `DownloadDirect.list` 中，包括战网的 `blzddist2-a.akamaihd.net` 至
`blzddist4-a.akamaihd.net`。该列表使用 jsDelivr 提交号地址，避免转换器复用旧缓存。
修改时先推送清单，再更新 `pref.ini` 中的提交号，重新生成并发布 `pref_generated.ini`。
核对转换器返回的域名，并确认 `DownloadProcesses.list` 也能获取。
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
