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
