# 私有 Mihomo 订阅

普通转换继续走 `/sub`。私有入口为 `/private/<64 位十六进制密钥>/sub?target=clash&url=...&config=...`。所有设备共用同一密钥，持有者可以下载节点密码。撤销订阅无法撤销已下载的节点凭据。

## 在 Windows 上使用

在仓库根目录使用 PowerShell。需要 OpenSSH 和免交互 SSH 登录，服务器账号须能通过 `sudo -n` 读取对应密钥。默认连接 `graywolf.top`。可通过 `-Server`、`-Router` 指定 SSH 别名，也可在 `private_sub/copy.local.json` 保存以下设置，命令行参数优先。该文件已忽略，仅填写登录目标，不要写入密钥。

```json
{"server": "user@example.org", "router": "root@router.lan"}
```

```powershell
# 复制密钥，粘贴到本站首页的“Private 密钥（可选）”
.\private_sub\copy.ps1 Key
# 复制自定义后端，粘贴到 Sub-Web 的“自定义后端 API 地址”
.\private_sub\copy.ps1
# 复制路由器第一条订阅的本站短链，或用长链参数生成 Private 链接
.\private_sub\copy.ps1 Subscription
```

上面三种方式任选一种。推荐保留默认后端，只填写密钥。Subscription 需要能通过 SSH 连接路由器，读取 OpenClash 订阅索引 0。本站短链会原样复制，是否含 MyVPS 取决于该短链的目标。本站普通或 Private 长链会保留转换参数并使用当前 Private 密钥。加 `-CheckOnly` 只验证取值，不修改剪贴板。避免剪贴板云同步、公共短链和在线解析器。用完清理剪贴板历史。

密钥留空可生成普通长链。填入密钥时，页面限定本站后端、Clash 完整配置，默认配置自动使用本项目规则，手动选择的规则优先。密钥和私有结果以密码框显示，不写入浏览器存储。长链在下载时验证密钥，短链在创建时验证。详见[短链管理与部署](short.md)。

在 [Sub-Web](https://sub.graywolf.top/) 选择 Clash，填原机场订阅和本项目远程配置，关闭纯节点列表，生成普通长链接。WebUI 会自动追加 `/sub`。仅在自己的受信设备上使用。默认规则源不可用时可填写 [jsDelivr 镜像](https://testingcf.jsdelivr.net/gh/VictoriqueDeBlois/sub_rule@master/pref_generated.ini)，镜像可能缓存旧版。

私有服务只在默认 GitHub Raw 配置触发转换器的外部配置 400 时重试该镜像。其他转换参数传给本机 Subconverter。输出保留机场 Provider URL，含 MyVPS 单个 Trojan 节点和凭据，不下发 MyVPS Provider URL。服务器每小时按需刷新内存中的节点，刷新失败返回错误。保留源节点的证书校验设置，强制直连、启用 UDP。缺少 AI 规则、分组不兼容、重名、自动收集全部节点时拒绝生成。客户端已缓存的 AI 选择需单独检查。

路由器现有本地 hook 适用于普通订阅。切换私有订阅前应先停用旧 MyVPS hook 并完整重生成，避免重复注入。保留旧订阅和 hook 供回滚。

## 代码与测试

| 文件 | 职责 |
|---|---|
| server.py、private-sub.service、location.conf | 校验密钥，转换 Clash 配置并加入 MyVPS |
| short.py、short-sub.service | 创建、管理和解析加密存储的短链 |
| admin.html、admin.js、admin.css | 独立的短链管理页 |
| build_web.py | 读取固定版本的 Sub-Web 静态资源，构建带 Private 输入框和短链按钮的页面 |

仓库根目录的常规测试和这里的扩展测试分别运行。扩展测试使用虚构订阅和内存数据库，无需生产凭据、容器或 SSH。安装 [uv](https://docs.astral.sh/uv/) 后在仓库根目录执行以下命令，或在独立 Python 环境中用 pip 安装 requirements.txt 后运行同样的 unittest 命令。

```sh
python -X utf8 -m unittest discover
uv run --no-project --with-requirements private_sub/requirements.txt python -X utf8 -m unittest discover -s private_sub
```

## 服务端部署与回滚

### Sub-Web 首页扩展

已验证的容器名为 `subweb`，镜像为 `stilleshan/subweb@sha256:36016b50f2d1d0116c8466f1fc32dc12316becaf2c8c839aa3b0dc18971a9de2`。先部署下方的私有转换服务和[短链后端](short.md)，再切换页面。

将 build_web.py 安装到 /opt/private-sub，执行 `sudo python3 /opt/private-sub/build_web.py`。脚本从 subweb 容器读取原始 JS，核对 SHA-256 后在同目录生成两个版本化文件。若上游升级，需重新核对 Vue 组件代码、入口文件及替换位置。当前版本号为 `931480bd204f`。在 HTTPS server 中加入以下两个精确路径，并在已有的首页 `location = /` 内追加下方的 sub_filter，保留原有的清空上游 Accept-Encoding 设置和 config.js 替换。

```nginx
location = /js/app.931480bd204f.js { alias /opt/private-sub/app.931480bd204f.js; default_type application/javascript; }
location = /js/879.931480bd204f.js { alias /opt/private-sub/879.931480bd204f.js; default_type application/javascript; }
# 以下一行放在 location = / 内
sub_filter 'src="/js/app.d1d9196c.js"' 'src="/js/app.931480bd204f.js"';
```

检查 `nginx -t` 再 reload。回滚页面时移除这三处新增指令即可，服务端修改前备份为 /etc/private-sub/sub.conf.before-web。上游容器未修改。

### 私有转换后端

依赖 Linux systemd、Python 3.10+、PyYAML、Nginx HTTPS 和已有的本机 Subconverter-Extended（127.0.0.1:25500）。Ubuntu 可安装 `python3-yaml`、`openssl`。将本目录的 server.py 和 location.conf 安装到 root 所有的 /opt/private-sub，并把 unit 安装到 /etc/systemd/system。

1. 创建 root 专用目录 /etc/private-sub（0700）。首次用 `openssl rand -hex 32` 生成 key 文件，将 HTTPS Provider 地址安全写入 provider 文件，权限均为 0600。支持 URL 中的 Basic Auth，拒绝重定向。不要在命令参数中传入凭据。
2. 执行 `systemctl daemon-reload` 和 `systemctl enable --now private-sub`。systemd 使用 LoadCredential 向动态用户提供文件。更换密钥或 Provider 后重启服务。
3. 在 HTTPS server 内加入 `include /opt/private-sub/location.conf;`。在 http 级定义 `log_format sub_safe '$time_iso8601 $request_method $status $body_bytes_sent $request_time';`，该站点两个 server 的 access_log 使用 sub_safe，error_log 限制为 crit。执行 `nginx -t` 后 reload。转换器 /base/pref.toml 的 advanced.log_level 设为 fatal 并重启容器。当前容器无配置挂载，重建容器需重新应用并检查日志。历史日志可能含机场链接。
4. 验收错误密钥 404、非 Clash 请求 422、私有订阅 no-store、普通订阅无私有节点。用 Mihomo 的 `-t` 校验临时配置，勿打印或长期保存响应。
5. 本机部署前备份位于 /etc/private-sub/sub.conf.before 和 converter.before.toml。回滚时先比较后续改动，移除私有 location、检查并重载 Nginx，再执行 `systemctl disable --now private-sub`。建议保留日志脱敏。需要恢复转换器配置时可从备份还原后重启容器。
