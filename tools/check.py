"""Check shared list syntax, ordered profile references and representative domain matches."""
from ipaddress import ip_network
from pathlib import Path
import json
import re

from build import POLICY, RAW, ROOT


def lines(file):
    return (ROOT / file).read_text(encoding="utf-8").splitlines()


# Nikki checks for this key before merging local providers.
assert 'proxies: []' in lines("mihomo/config.yaml")
mh = [json.loads(line[4:]) for line in lines("mihomo/config.yaml") if line.startswith('  - "')]
sr = lines("ios/config.conf")
# The phone must capture the home subnet before any private-network bypass or DIRECT rule.
home = ip_network("192.168.124.0/24")
general = sr[sr.index("[General]") + 1:sr.index("[Host]")]
assert "dns-server = system" in general
assert "use-local-host-item-for-proxy = true" in general
assert "always-real-ip = jiucai.net, *.jiucai.net" in general
hosts = sr[sr.index("[Host]") + 1:sr.index("[Proxy Group]")]
assert sr.count("[Host]") == 1
for name in ("jiucai.net", "ha.jiucai.net", "pve.jiucai.net"):
    assert f"{name} = 192.168.124.47" in hosts


def routes(key):
    value, = [line.split("=", 1)[1] for line in general if line.startswith(key + " =")]
    return [ip_network(entry.strip()) for entry in value.split(",")]


assert routes("tun-included-routes") == [home]
excluded = routes("tun-excluded-routes")
assert not any(home.overlaps(route) for route in excluded)
assert ip_network("100.64.0.0/10") in excluded
groups = dict(line.split(" = ", 1) for line in sr[sr.index("[Proxy Group]") + 1:sr.index("[Rule]")] if line)
assert groups["GPT"] == "select,GPT-Auto,GPT-Emergency,select=0"
assert groups["Files"] == "select,DIRECT,Files-Line,select=0"
filters = {}
for name, options in groups.items():
    if name in ("GPT", "Files"):
        continue
    kind, *params = options.split(",")
    params = dict(p.split("=", 1) for p in params)
    filters[name] = re.compile(params.pop("policy-regex-filter"))
    if name in ("GPT-Emergency", "Files-Line"):
        assert kind == "select" and not params
    else:
        url = "https://chatgpt.com/robots.txt" if name == "GPT-Auto" else "https://www.gstatic.com/generate_204"
        assert kind == "url-test" and params == dict(interval="300", tolerance="80", timeout="5", url=url)

for node, expected in [
    ("日本S01 | IEPL", {"GPT-Auto", "JP", "Overseas"}),
    ("A | 🇯🇵 VIP²日本01-5.0x |三网", {"GPT-Auto", "JP", "Overseas"}),
    ("日本09-8.0x |三网", {"GPT-Emergency"}),
    ("日本10-18x |优化", {"GPT-Emergency"}),
    ("日本10-18.1x |优化", set()),
    ("美国S02 | IEPL | x1.5", {"US", "Overseas"}),
    ("美国01-5.1x |三网", set()),
    ("德国03-0.8x |直连", {"Overseas"}),
    ("香港S03 | x0.8", {"Overseas"}),
    ("台湾S01 | IEPL | x2", {"Overseas"}),
    ("日本S05 | 下载专用 | x0.01", {"Files-Line"}),
    ("日本S05 | 下载专用 | x1", set()),
    ("免费-日本1-Ver.7", set()),
    ("日本S01 | 免费", set()),
    ("香港01-1.0x |待修复", set()),
    ("[IPV6]日本01-1.0x", set()),
]:
    assert {name for name, pattern in filters.items() if pattern.search(node)} == expected, node

assert sr.count("[Rule]") == 1
sr = sr[sr.index("[Rule]") + 1:]
assert sr[0] == f"IP-CIDR,{home},TAILSCALE,no-resolve"
assert "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve" in sr
assert all("TAILSCALE" not in rule and str(home) not in rule for rule in mh)
assert sr[-3] == "IP-CIDR,192.168.124.47/32,TAILSCALE"
# Compare shared rules after excluding the two iOS-only Tailscale entries.
sr = sr[1:-3] + sr[-2:]
shared = [rule for rule in mh if not rule.startswith("DOMAIN-REGEX,")]
assert shared[:-1] == [rule.replace(RAW + "/", "").replace(".list,", ",") for rule in sr[:-1]]
assert shared[-2:] == ["GEOIP,CN,DIRECT", "MATCH,Overseas"] and sr[-1] == "FINAL,Overseas"
assert [rule for rule in shared if rule.startswith("RULE-SET,")] == [
    f"RULE-SET,{name},{target}" for name, target, _, _ in POLICY
]
# DNS must honor the same overlaps as traffic, notably GitHub vs Microsoft.
dns = []
for line in lines("mihomo/config.yaml"):
    entry = re.fullmatch(r"    'rule-set:([A-Za-z,]+)': (.+)", line)
    if entry:
        regions = re.findall(r"#([A-Za-z]+)", entry[2])
        target = regions[0] if regions else "DIRECT"
        dns.extend((name, target) for name in entry[1].split(","))
assert dns == [(name, "GPT" if name == "OpenAI" else target) for name, target, _, _ in POLICY[:-1]]
assert "  nameserver: ['https://1.1.1.1/dns-query#Overseas']" in lines("mihomo/config.yaml")

assert lines("mihomo/config.yaml").count("    proxy: Overseas") == len(POLICY)
rules = {}
for name, _, _, _ in POLICY:
    url = f"{RAW}/{name}.list"
    assert f"    url: {url}" in lines("mihomo/config.yaml")
    values = lines(Path("rules") / f"{name}.list")
    assert values and values == sorted(set(values))
    assert all(re.fullmatch(r"DOMAIN(?:-SUFFIX)?,[a-z0-9_.-]+", row) for row in values)
    rules[name] = set(values)


def match(host, profile):
    parts = host.split(".")
    keys = {"DOMAIN," + host} | {"DOMAIN-SUFFIX," + ".".join(parts[i:]) for i in range(len(parts))}
    for row in profile:
        kind, *args = row.split(",")
        if kind == "DOMAIN-SUFFIX" and f"{kind},{args[0]}" in keys:
            return kind, args[1]
        if kind == "RULE-SET" and keys.intersection(rules[args[0]]):
            return args[0], args[1]
        if kind == "DOMAIN-REGEX" and re.search(args[0], host):
            return kind, args[1]
    return None  # GEOIP and the final fallback require a resolved address.


cases = {
    ("Local", "DIRECT"): "login.tailscale.com printer.local",
    ("Finance", "DIRECT"): "www.eastmoney.com www.sse.com.cn",
    ("Download", "DIRECT"): "swcdn.apple.com download.microsoft.com steamcontent.com",
    ("DOMAIN-SUFFIX", "Files"): "dl.google.com release-assets.githubusercontent.com objects.githubusercontent.com",
    ("DOMAIN-SUFFIX", "GPT"): "chatgpt.com api.openai.com chat.openai.com codex.openai.com cdn.oaistatic.com",
    ("OpenAI", "JP"): "sora.com",
    ("Gemini", "US"): "gemini.google.com aistudio.google.com generativelanguage.googleapis.com",
    ("GitHub", "Overseas"): "github.com raw.githubusercontent.com api.githubcopilot.com",
    ("Media", "JP"): "www.youtube.com rr1.googlevideo.com www.netflix.com www.disneyplus.com",
    ("Office", "DIRECT"): "www.microsoft.com www.apple.com",
    ("China", "DIRECT"): "www.jd.com www.taobao.com www.google.cn",
    ("Google", "Overseas"): "www.google.com",
}
for expected, hosts in cases.items():
    for host in hosts.split():
        for profile in [mh, shared]:
            found = match(host, profile)
            assert found == expected, (host, expected, found)
assert match("chatgpt-async-webps-prod-test-1.webpubsub.azure.com", mh) == ("DOMAIN-REGEX", "GPT")
print(f"{len(rules)} lists, {sum(map(len, rules.values()))} entries, "
      f"{sum(len(v.split()) for v in cases.values())} domain cases per profile passed.")
