# Graywolf 自用订阅短链

在 [Sub-Web](https://sub.graywolf.top/) 填入 HTTP(S) 机场订阅，保留本站后端。多个订阅按原界面分行输入。短链不接受任意目标网址、直接粘贴的节点协议或自定义转换后端。

- **Private**　在项目根目录执行 `.\private_sub\copy.ps1 Key`，将密钥粘贴到 Private 框，选择 Clash 完整配置，点击「短链」。
- **普通**　Private 框留空，点击「短链」后在弹窗中用同一把 Private 密钥授权。结果不包含 MyVPS。
- **管理**　执行 `.\private_sub\copy.ps1 Admin`，在 [管理页](https://s.graywolf.top/) 输入独立的管理密钥。支持复制、备注、设置有效期、替换长链接、禁用、启用和删除。替换时必须粘贴完整的本站转换链接。备注为明文，勿填凭据。

每次创建都会得到独立的随机 22 字符短码，默认永久有效。客户端直接订阅该 HTTPS 地址，不需要登录。只在自己的设备使用。短链持有人可以下载含节点密码和机场 Provider 地址的配置。禁用、过期或删除只影响后续请求。成功次数按服务端生成响应统计，无法证明设备导入或实际使用。

## 部署

1. 先部署[私有转换服务](README.md)。短链服务使用同目录的 server.py，另需 Ubuntu 的 python3-cryptography。安装 short.py 和 admin.html、admin.js、admin.css 到 /opt/private-sub，安装 short-sub.service 到 /etc/systemd/system。文件归 root 所有，服务只读。
2. 在 root 专用目录 /etc/private-sub 首次生成 short-admin 和 short-cipher，权限 0600。前者用 `openssl rand -hex 32`，后者用 `python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`。直接将输出重定向到对应文件，使用 umask 077 和 noclobber 防止覆盖。不要重新生成已有加密密钥。
3. 在服务器运行 `sudo ~/script/bash_scripts/generate_nginx_proxy.sh`，新站点填写 s.graywolf.top、根路径 /、端口 18572，并选择 HTTPS。保留 /etc/nginx/proxy-routes/s/route-2f.conf 由脚本管理。原脚本 proxy_read_timeout 为 60 秒，转换过慢可能收到 504。
4. 站点 /etc/nginx/sites-available/s.conf 的两个 server 均关闭 access_log，error_log 指向 /dev/null。http 层定义 `limit_req_zone $binary_remote_addr zone=subscription_links:1m rate=3r/s;`。在 TLS server 中设置以下保护，运行 `nginx -t` 后 reload。

```nginx
client_max_body_size 16k;
client_body_buffer_size 32k;
proxy_max_temp_file_size 0;
limit_req zone=subscription_links burst=15 nodelay;
limit_req_status 429;
add_header Cache-Control "private, no-store" always;
add_header Referrer-Policy "no-referrer" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Content-Security-Policy "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'" always;
add_header Strict-Transport-Security "max-age=31536000" always;
```

5. 执行 `systemctl daemon-reload` 和 `systemctl enable --now short-sub`。将 Sub-Web 挂载的 conf/config.js 中 shortUrl 设为 https://s.graywolf.top，并按 README 重建首页。新页面 POST JSON 至 /api/create，旧版 /short 不接收请求。
6. 验收无权限创建和管理返回 403，未知短码返回 404。创建临时短链，检查无重定向、no-store、Mihomo 校验、禁用和过期后 404。删除测试短链。确认 certbot.timer 启用。

## 维护

SQLite 文件为 /var/lib/short-sub/links.sqlite，使用 SQLite backup API 备份。短码和转换参数使用 Fernet 加密，查询索引为 SHA-256。将 short-cipher 与数据库分开安全保管。恢复必须同时具备两者。轮换 Private 密钥后重启 private-sub 和 short-sub，旧短链仍有效，泄露时需另行禁用或删除。轮换管理密钥仅需重启 short-sub。

需要停用时先关闭前端创建入口，然后停止 short-sub 并保留数据库。/etc/private-sub 下的 sub.conf.before-short、config.js.before-short 和 s.conf.certbot 供差异核对。回滚时不要恢复第三方短链或带原始路径的日志。
