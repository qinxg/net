"""Render both public profiles from the same ordered policy and GeoSite snapshot."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/qinxg/net/main/rules"
SHA256 = "3f0a3587c23ad94855c839bf5429ffbd7aba752d14757f2ebc340cb262395624"
# File, policy, GeoSite categories, extra suffixes. Earlier entries win.
POLICY = [
    ("Local", "DIRECT", "tailscale", "lan local home.arpa ts.net tailscale.com tailscale.io"),
    ("Finance", "DIRECT", "category-bank-cn",
     "eastmoney.com 10jqka.com.cn ths123.com xueqiu.com sse.com.cn szse.cn chinaclear.cn"),
    ("Download", "DIRECT", "",
     "windowsupdate.com windowsupdate.microsoft.com update.microsoft.com delivery.mp.microsoft.com "
     "download.microsoft.com dl.delivery.mp.microsoft.com download.windowsupdate.com "
     "swcdn.apple.com swdownload.apple.com mesu.apple.com updates.cdn-apple.com "
     "steamcontent.com steamserver.net dl.google.com release-assets.githubusercontent.com "
     "objects.githubusercontent.com"),
    ("OpenAI", "JP", "openai", "openai.com chatgpt.com oaistatic.com oaiusercontent.com"),
    ("Gemini", "US", "google-gemini", "gemini.google.com generativelanguage.googleapis.com aistudio.google.com"),
    ("GitHub", "Overseas", "github", "github.com githubusercontent.com githubassets.com githubcopilot.com"),
    ("Media", "JP", "youtube netflix disney", "googlevideo.com ytimg.com"),
    ("Office", "DIRECT", "apple microsoft", ""),
    ("China", "DIRECT", "cn google-cn", "cn"),
    ("Google", "Overseas", "google", "gstatic.com"),
]

# Inline exceptions precede the shared lists so existing clients keep direct downloads.
OVERRIDES = {
    "Download": ("Files", "dl.google.com release-assets.githubusercontent.com objects.githubusercontent.com"),
    "OpenAI": ("GPT", "chatgpt.com openai.com chat.com oaistatic.com oaiusercontent.com chatgpt.livekit.cloud"),
}
NORMAL = r"(?:[0-4](?:\.\d+)?|5(?:\.0+)?)"
EMERGENCY = r"(?:5\.\d*[1-9]\d*|(?:[6-9]|1[0-7])(?:\.\d+)?|18(?:\.0+)?)"
FILES = r"(?i)^(?!.*(?:免费|待修复|ipv6)).*下载专用\s*\|\s*x0\.01$"
REGIONS = {"GPT": "日本", "JP": "日本", "US": "美国", "Overseas": r"[^ |]+"}


def node_filter(region, rate=NORMAL, unmarked=True):
    # Both raw phone names and the router's locally prefixed names are supported.
    optional = "?" if unmarked else ""
    return (r"(?i)^(?!.*(?:下载|免费|待修复|ipv6))"
            rf"(?:.*{region}S\d+(?:\s*\|\s*IEPL)?(?:\s*\|\s*x{rate}){optional}$"
            rf"|.*{region}\d+-{rate}x(?:\s*\||$))")


def router_groups():
    groups = ["proxy-groups:"]
    for name, region in REGIONS.items():
        rate = f"(?:{NORMAL}|{EMERGENCY})" if name == "GPT" else NORMAL
        for hidden in (False, True):
            groups.extend([
                "  - name: " + name + ("-Auto" if hidden else ""),
                "    type: select",
                "    hidden: true" if hidden else f"    proxies: [{name}-Auto]",
                "    include-all: true",
                f"    filter: '{node_filter(region, rate)}'",
                "    empty-fallback: REJECT",
            ])
    return groups + [
        "  - name: Files", "    type: select", "    proxies: [DIRECT]",
        "    include-all: true", f"    filter: '{FILES}'",
    ]


def phone_groups():
    groups = ["GPT = select,GPT-Auto,GPT-Emergency,select=0",
              "GPT-Emergency = select,policy-regex-filter=" + node_filter("日本", EMERGENCY, False)]
    for name, region in REGIONS.items():
        group = "GPT-Auto" if name == "GPT" else name
        url = "https://chatgpt.com/robots.txt" if name == "GPT" else "https://www.gstatic.com/generate_204"
        groups.append(f"{group} = url-test,policy-regex-filter={node_filter(region)},"
                      f"interval=300,tolerance=80,timeout=5,url={url}")
    return groups + ["Files = select,DIRECT,Files-Line,select=0",
                     "Files-Line = select,policy-regex-filter=" + FILES]


def fields(data):
    """Iterate varint and length-delimited fields in the pinned GeoSiteList."""
    it = iter(data)

    def number(b):
        n = b & 127
        shift = 7
        while b & 128:
            b = next(it)
            n |= (b & 127) << shift
            shift += 7
        return n

    for b in it:
        tag = number(b)
        v = number(next(it))
        if tag & 7 == 2:
            v = bytes(next(it) for _ in range(v))
        elif tag & 7 != 0:
            raise ValueError(tag)
        yield tag >> 3, v


def load_geosite(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected geosite.dat version. Verify the release digest.")
    wanted = {key for _, _, categories, _ in POLICY for key in categories.split()}
    sites = {}
    for tag, entry in fields(raw):
        if tag != 1:
            continue
        items = list(fields(entry))
        name = next(value.decode().lower() for key, value in items if key == 1)
        if name in wanted:
            sites[name] = [dict(fields(value)) for key, value in items if key == 2]
    return sites


def write(relative, lines):
    path = ROOT / relative
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def build(path):
    sites = load_geosite(path)
    # The phone template puts the Tailscale subnet before these shared direct routes.
    private = [
        f"IP-CIDR,{cidr},DIRECT,no-resolve"
        for cidr in ("10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
                     "172.16.0.0/12", "192.168.0.0/16", "224.0.0.0/4")
    ] + [
        f"IP-CIDR6,{cidr},DIRECT,no-resolve"
        for cidr in ("::1/128", "fc00::/7", "fe80::/10", "ff00::/8")
    ]
    providers, mihomo, rocket = [], private.copy(), private.copy()
    for name, target, keys, extra in POLICY:
        rules = {"DOMAIN-SUFFIX," + domain for domain in extra.split()}
        regex = set()
        for key in keys.split():
            for item in sites[key]:
                kind, value = item.get(1, 0), item[2].decode()
                if kind == 1:
                    regex.add(value)
                    continue
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
                    raise ValueError(value)
                prefix = {2: "DOMAIN-SUFFIX", 3: "DOMAIN"}[kind]
                rules.add(f"{prefix},{value.lower()}")
        write(f"rules/{name}.list", sorted(rules))
        url = f"{RAW}/{name}.list"
        providers.extend([
            f"  {name}:", "    type: http", "    behavior: classical", "    format: text",
            f"    url: {url}", f"    path: ./providers/rule/net-{name}.list",
            "    proxy: Overseas", "    interval: 86400",
        ])
        if name in OVERRIDES:
            group, suffixes = OVERRIDES[name]
            for domain in suffixes.split():
                rule = f"DOMAIN-SUFFIX,{domain},{group}"
                mihomo.append(rule)
                rocket.append(rule)
        mihomo.append(f"RULE-SET,{name},{target}")
        # Do not broaden regexes to shared CDN suffixes for iOS.
        for r in sorted(regex):
            group = "GPT" if name == "OpenAI" and r.startswith("^chatgpt-") else target
            mihomo.append(f"DOMAIN-REGEX,{r},{group}")
        rocket.append(f"RULE-SET,{url},{target}")
        print(f"{name}: {len(rules)} shared, {len(regex)} Mihomo regex")
    mh = (ROOT / "mihomo/base.yaml").read_text(encoding="utf-8").rstrip()
    sr = (ROOT / "ios/base.conf").read_text(encoding="utf-8").rstrip()
    write("mihomo/config.yaml", [
        mh, *router_groups(), "", "rule-providers:", *providers, "", "rules:",
        *("  - " + json.dumps(rule) for rule in mihomo + ["GEOIP,CN,DIRECT", "MATCH,Overseas"]),
    ])
    write("ios/config.conf", [sr, *phone_groups(), "", "[Rule]",
                              "IP-CIDR,192.168.124.0/24,TAILSCALE,no-resolve",
                              *rocket, "IP-CIDR,192.168.124.47/32,TAILSCALE",
                              "GEOIP,CN,DIRECT", "FINAL,Overseas"])


if __name__ == "__main__":
    build(Path(sys.argv[1]))
