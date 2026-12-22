# net

两端共享域名分类，按当前网络各自测速选线。公开配置包含家庭域名、内网地址及网段，节点订阅、凭据和设备访问权限在本地管理。导入前保留原配置。

| 客户端 | 远程配置地址 | 还需在本地准备 |
| --- | --- | --- |
| Nikki / Mihomo | [config.yaml](https://raw.githubusercontent.com/qinxg/net/main/mihomo/config.yaml) | 节点提供者、选线任务、局域网接管范围和 DNS |
| iOS | [config.conf](https://raw.githubusercontent.com/qinxg/net/main/ios/config.conf) | 节点订阅、策略组选项、Tailscale 登录及按需连接 |

复制表中链接即可订阅。两端共用 [rules](rules) 的文本清单。Mihomo 经 Overseas 组每 24 小时刷新清单。iOS 按客户端的规则集更新设置刷新。变更策略组或规则顺序后需要刷新主配置。下载主配置需要能访问 raw.githubusercontent.com。

## 规则顺序

从上到下首次命中即生效。分组依据两类节点名称筛选，如 `日本S01 | IEPL` 和 `日本01-1.5x |线路`。首次使用或改名后要检查候选和实际出口。常规分组排除免费、下载、待修复、IPv6 标记和超过上限的节点，未标倍率的普通 S 线路暂按 1 倍估算。

| 顺序 | 范围 | 目标 |
| --- | --- | --- |
| 手机优先 | 仅 iOS 的家庭网段 `192.168.124.0/24` | TAILSCALE |
| 1 | 其余私有及本地地址、局域网域名、Tailscale 服务 | 直连 |
| 2 | 国内银行、证券和行情 | 直连 |
| 3 | Google 的 dl.google.com、GitHub 的 release-assets 和 objects 下载域名 | Files，默认直连 |
| 3 | 其余指定系统更新和 Steam 下载 | 直连 |
| 4 | ChatGPT、Codex、OpenAI API 及指定关联域名，其余 OpenAI 域名 | GPT 日本组，其余 JP |
| 5 | Gemini 和 AI Studio | US |
| 6 | GitHub、Copilot | Overseas 跨区 |
| 7 | YouTube、Netflix、Disney+ | JP |
| 8 | Apple、Microsoft | 直连 |
| 9 | 国内域名、Google 中国服务 | 直连 |
| 10 | 其余 Google 服务 | Overseas |
| 仅 iOS | 前面未命中、解析到 `192.168.124.47/32` 的请求 | TAILSCALE |
| 11 | 客户端 GeoIP 判断为中国的地址 | 直连 |
| 12 | 其余流量 | Overseas |

**下载。** Files 仅按上述三个域名匹配，不能根据文件大小或扩展名识别所有下载。直连慢时，在 Nikki 的 Files 中点选带有下载专用和 x0.01 标记的节点，在手机上先选 Files-Line 内的节点，再将 Files 切至 Files-Line。用完切回 DIRECT。无匹配线路时保持直连。倍率依赖供应商标注。

共享清单包含精确域名和域名后缀。上游另有 16 处正则匹配，涉及 OpenAI 异步连接、流媒体和部分 CDN。仅 [Mihomo 规则](https://wiki.metacubex.one/config/rules/) 使用这些正则。iOS 继续按后续规则判断，避免将整个共享云域名划到同一地区。两端的 DNS 和 GeoIP 数据也可能导致结果不同。

## Nikki

1. 在配置管理中新建远程配置，填入上表的 YAML 地址。保留现有配置及服务开关。
2. 参考 [混入模板](mihomo/mixin.example.yaml)，在本地填写两个订阅。保留本地 DNS 例外和访问控制。旧混入若定义了同名策略组或置顶 GPT 规则，迁移时先备份并移除重复项，避免覆盖主配置。检查 DNS 监听、端口、防火墙和节点候选。
3. 将核对过的 [choose.uc](mihomo/choose.uc) 保存到路由器 `/etc/nikki/choose.uc`。订阅 YAML 不会自动安装或更新脚本。脚本使用 OpenWrt 的 ucode、curl 和 Nikki 本机控制接口。先执行 `/usr/bin/ucode /etc/nikki/choose.uc`，在实时面板核实四组都已选线。按需将下方任务加入 root 的 crontab，若主提供者名称不同，替换 A-Primary。

```text
*/5 * * * * NET_PRIMARY=A-Primary /usr/bin/flock -n /var/lock/home-nikki-auto.lock /usr/bin/ucode /etc/nikki/choose.uc >/dev/null 2>&1
```

4. GPT、JP、US、Overseas 默认选同名的 `-Auto` 内层组。脚本只操作内层组，外层手选可固定节点。未运行任务时不会自动优选。GPT 测 ChatGPT robots.txt 的 HTTP 200，其余测 gstatic 204。只采纳当轮返回延迟且对应地址健康的节点。失败时保留原选择，等下一轮再测。

常规优先 ≤2 倍。该档全断或最快仍超过 350 ms 且升档至少快 80 ms 时可用至 5 倍。每档距最快 80 ms 内优先低倍率，再优先主提供者、当前节点。只有 GPT 组在 5 倍以内全部失败时才自动扩大至 18 倍，恢复后降档。测速反映 HTTPS 响应时间，未测持续带宽。

参考 [Mihomo 规则集](https://wiki.metacubex.one/config/rule-providers/content/) 和 [策略组](https://wiki.metacubex.one/config/proxy-groups/)。

## iOS

1. 在「配置」中更新原来的 `ios/config.conf`，保持手机上的节点订阅。GPT 默认选 GPT-Auto，JP、US 和 Overseas 使用独立的 url-test，周期 300 秒，切换容差 80 ms。自动选线限定 ≤5 倍，手机按自身网络的延迟选节点，不执行路由器的分档和服务商优先算法。参考[分组说明](https://github.com/LOWERTOP/Shadowrocket/wiki#代理分组类型)。
   GPT 低档不可用时，先在 GPT-Emergency 中选择超过 5 倍且不超过 18 倍的日本节点，再将 GPT 切到 GPT-Emergency。恢复后手动切回 GPT-Auto。遇到空组先检查本地订阅和节点命名。
2. 已添加过的手机需要更新一次主配置并重连。全局路由选「配置」，在「设置 → Tailscale」中登录并打开「使用 Tailscale 子网」。家里的子网路由须已获批准且账号有访问权限。
3. 手机用 [Hosts](https://github.com/LOWERTOP/Shadowrocket/wiki#hosts) 把 `jiucai.net`、`ha.jiucai.net` 和 `pve.jiucai.net` 解析到 `192.168.124.47`。保留 `always-real-ip`，按解析后的家庭 IP 分流，不再按域名后缀指定 Tailscale。路由器管理仅在家庭局域网使用。
4. 主配置将 `192.168.124.0/24` 加入 TUN 包含路由，并在局域网直连规则前交给 Tailscale。TUN 旁路保留 `100.64.0.0/10`，不含 `192.168.0.0/16`。如果有本地扩展，检查合并后的旁路和规则顺序，避免覆盖。其余 `192.168.*.*` 仍走直连。
5. 在手机「设置 → 按需求连接」里把家庭 Wi-Fi 断开放在其他网络连接之前，关闭「始终开启」。有同名 Wi-Fi 时，在同一条断开规则里同时限定 SSID 和家庭 DNS 服务器地址。如果两项也相同，改用手动断开。家庭 Wi-Fi 使用路由器自动分配的 DNS。这些选项由手机保存。切换蜂窝和家庭 Wi-Fi，分别用 Safari 打开 [导航](https://jiucai.net/) 验证。

## 维护和复验

```mermaid
flowchart LR
    A[公开 GeoSite] --> B[按策略生成]
    C[分类和顺序] --> B
    B --> D[共享域名清单]
    B --> E[Mihomo 配置]
    B --> F[iOS 配置]
    E --> D
    F --> D
```

在 [tools/build.py](tools/build.py) 修改 POLICY、OVERRIDES 和分组生成逻辑。客户端基础设置分别在 [mihomo/base.yaml](mihomo/base.yaml) 和 [ios/base.conf](ios/base.conf)。使用 Python 3.10+ 和 GitHub CLI 在仓库根目录执行以下命令。

```powershell
gh release download 202611262204 --repo Loyalsoldier/v2ray-rules-dat --pattern geosite.dat
python tools/build.py geosite.dat
python tools/check.py
git diff --stat
```

生成器校验固定版本的 SHA-256。更新上游时，核对来源及摘要后再修改版本和摘要。检查脚本验证清单、两端顺序和域名样例，不能证明节点可达或手机实机行为。提交时只包含公共规则、模板、说明与生成工具，避免上传本地混入文件、缓存和日志。

域名数据取自 [Loyalsoldier/v2ray-rules-dat 202611262204](https://github.com/Loyalsoldier/v2ray-rules-dat/releases/tag/202611262204)，包含 [v2fly/domain-list-community](https://github.com/v2fly/domain-list-community) 数据。此处于 2026-12-22 筛选、合并、补充并转换为文本清单和客户端规则。保留上游许可 [GPL-3.0](LICENSES/GeoSite-GPL-3.0.txt) 和 [MIT](LICENSES/V2Fly-MIT.txt)。
