# NetworkRules

一套域名分类，两份按客户端生成的分流配置。手机配置包含回家用的内网网段。节点订阅、凭据和设备访问权限都由本地管理。导入前保留原配置，单独新增配置，完成本地设置后再决定是否启用。

| 客户端 | 远程配置地址 | 还需在本地准备 |
| --- | --- | --- |
| Nikki / Mihomo | [config.yaml](https://raw.githubusercontent.com/qinxg/NetworkRules/main/mihomo/config.yaml) | 两个节点提供者、策略组选项、局域网接管范围和 DNS |
| Shadowrocket | [config.conf](https://raw.githubusercontent.com/qinxg/NetworkRules/main/shadowrocket/config.conf) | 节点订阅、策略组选项、Tailscale 登录及按需连接 |

复制表中链接地址即可订阅。两端共用 [rules](rules) 里的文本清单。Mihomo 通过 HK 组下载清单，每 24 小时刷新。首次加载前先配好本地节点订阅，确保 HK 组有可用节点。Shadowrocket 按客户端的规则集更新设置刷新。新增分类、变更顺序或调整策略组时，还需刷新主配置。下载主配置需要能访问 raw.githubusercontent.com。

## 规则顺序

从上到下首次命中即生效。JP、US、HK 分别是日本、美国、香港的手选组。首次使用和订阅改名后，逐组确认实际节点。分组按名称筛选，无法保证出口位置。

| 顺序 | 范围 | 目标 |
| --- | --- | --- |
| 手机优先 | 仅 Shadowrocket 的家庭网段 `192.168.124.0/24` | TAILSCALE |
| 1 | 其余私有及本地地址、局域网域名、Tailscale 服务 | 直连 |
| 2 | 国内银行、证券和行情 | 直连 |
| 3 | 指定系统更新、Steam 内容、Google 下载和 GitHub 下载域名 | 直连 |
| 4 | OpenAI、ChatGPT、Codex | JP |
| 5 | Gemini 和 AI Studio | US |
| 6 | GitHub、Copilot | HK |
| 7 | YouTube、Netflix、Disney+ | JP |
| 8 | Apple、Microsoft | 直连 |
| 9 | 国内域名、Google 中国服务 | 直连 |
| 10 | 其余 Google 服务 | HK |
| 11 | 客户端 GeoIP 判断为中国的地址 | 直连 |
| 12 | 其余流量 | HK |

共享清单包含精确域名和域名后缀。上游另有 16 处正则匹配，涉及 OpenAI 异步连接、流媒体和部分 CDN。仅 [Mihomo 规则](https://wiki.metacubex.one/config/rules/) 使用这些正则。Shadowrocket 继续按后续规则判断，避免将整个共享云域名划到同一地区。两端的 DNS 和 GeoIP 数据也可能导致结果不同。

## Nikki

1. 在配置管理中新建远程配置，填入上表的 YAML 地址。保留现有配置及服务开关。
2. 在本地准备 [混入模板](mihomo/mixin.example.yaml) 的副本。将两个 .invalid 示例地址替换为自己的订阅，仅在准备切换时合并到 Nikki 的混入配置。已有同名字段时合并内容，避免覆盖。模板以 A 和 B 区分来源，按供应商要求调整 User-Agent。
3. 检查混入后的配置。确认两家均加载了可用节点，分别手选 JP、US 和 HK。组内无匹配时使用 REJECT。检查 DNS 监听地址、端口、防火墙和访问控制，确保设备只由一套透明代理接管。不要把 DNS 监听端口开放到公网。
4. 启用后在连接面板核对来源设备、域名、命中规则和实际节点。网关上的设备例外、访问控制及订阅更新方式不随规则迁移。

参考 [Mihomo 规则集](https://wiki.metacubex.one/config/rule-providers/content/) 和 [策略组](https://wiki.metacubex.one/config/proxy-groups/)。

## Shadowrocket

1. 保留原配置和节点订阅。在「配置」中新添上表的远程配置。确认三个策略组能筛到节点，选择与网关对应的出口。
2. 已添加过的手机需要更新一次主配置并重连。全局路由选「配置」，在「设置 → Tailscale」中登录并打开「使用 Tailscale 子网」。家里的子网路由须已获批准且账号有访问权限。
3. 主配置已将 `192.168.124.0/24` 加入 TUN 包含路由，并将它交给首条 TAILSCALE 规则。TUN 旁路保留 `100.64.0.0/10`，不含 `192.168.0.0/16`。如果有本地扩展，检查合并后的旁路和规则顺序，避免覆盖。其余 `192.168.*.*` 仍走直连。
4. 保留按需连接设置。在家庭 Wi-Fi 断开手机代理，外出再连接。切换时分别验证蜂窝网络回家访问和家庭 Wi-Fi 直连，失败时恢复原配置。

参考 [Shadowrocket 手册](https://github.com/LOWERTOP/Shadowrocket/wiki/) 和 [策略组示例](https://github.com/LOWERTOP/Shadowrocket/blob/main/lazy_group.conf)。

## 维护和复验

```mermaid
flowchart LR
    A[公开 GeoSite] --> B[按策略生成]
    C[分类和顺序] --> B
    B --> D[共享域名清单]
    B --> E[Mihomo 配置]
    B --> F[Shadowrocket 配置]
    E --> D
    F --> D
```

分类、补充域名与优先级统一修改 [tools/build.py](tools/build.py) 中的 POLICY。客户端设置分别在 [mihomo/base.yaml](mihomo/base.yaml) 和 [shadowrocket/base.conf](shadowrocket/base.conf)。使用 Python 3.10+ 和 GitHub CLI 在仓库根目录执行以下命令。

```powershell
gh release download 202611262204 --repo Loyalsoldier/v2ray-rules-dat --pattern geosite.dat
python tools/build.py geosite.dat
python tools/check.py
git diff --stat
```

生成器校验固定版本的 SHA-256。更新上游时，核对来源及摘要后再修改版本和摘要。检查脚本验证清单、两端顺序和域名样例，不能证明节点可达或手机实机行为。提交时只包含公共规则、模板、说明与生成工具，避免上传本地混入文件、缓存和日志。

域名数据取自 [Loyalsoldier/v2ray-rules-dat 202611262204](https://github.com/Loyalsoldier/v2ray-rules-dat/releases/tag/202611262204)，包含 [v2fly/domain-list-community](https://github.com/v2fly/domain-list-community) 数据。此处于 2026-12-22 筛选、合并、补充并转换为文本清单和客户端规则。保留上游许可 [GPL-3.0](LICENSES/GeoSite-GPL-3.0.txt) 和 [MIT](LICENSES/V2Fly-MIT.txt)。
