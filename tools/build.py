"""Render both public profiles from the same ordered policy and GeoSite snapshot."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/qinxg/NetworkRules/main/rules"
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
    ("GitHub", "HK", "github", "github.com githubusercontent.com githubassets.com githubcopilot.com"),
    ("Media", "JP", "youtube netflix disney", "googlevideo.com ytimg.com"),
    ("Office", "DIRECT", "apple microsoft", ""),
    ("China", "DIRECT", "cn google-cn", "cn"),
    ("Google", "HK", "google", "gstatic.com"),
]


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
    # Standard private ranges only. Private VPN routes take priority in the local phone extension.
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
            f"    url: {url}", f"    path: ./providers/rule/NetworkRules-{name}.list",
            "    proxy: HK", "    interval: 86400",
        ])
        mihomo.append(f"RULE-SET,{name},{target}")
        # Do not broaden regexes to shared CDN suffixes for Shadowrocket.
        mihomo.extend(f"DOMAIN-REGEX,{r},{target}" for r in sorted(regex))
        rocket.append(f"RULE-SET,{url},{target}")
        print(f"{name}: {len(rules)} shared, {len(regex)} Mihomo regex")
    mh = (ROOT / "mihomo/base.yaml").read_text(encoding="utf-8").rstrip()
    sr = (ROOT / "shadowrocket/base.conf").read_text(encoding="utf-8").rstrip()
    write("mihomo/config.yaml", [
        mh, "", "rule-providers:", *providers, "", "rules:",
        *("  - " + json.dumps(rule) for rule in mihomo + ["GEOIP,CN,DIRECT", "MATCH,HK"]),
    ])
    write("shadowrocket/config.conf", [sr, "", "[Rule]", *rocket, "GEOIP,CN,DIRECT", "FINAL,HK"])


if __name__ == "__main__":
    build(Path(sys.argv[1]))
