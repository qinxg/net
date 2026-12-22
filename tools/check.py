"""Check shared list syntax, ordered profile references and representative domain matches."""
from pathlib import Path
import json
import re

from build import POLICY, RAW, ROOT


def lines(file):
    return (ROOT / file).read_text(encoding="utf-8").splitlines()


mh = [json.loads(line[4:]) for line in lines("mihomo/config.yaml") if line.startswith('  - "')]
sr = lines("shadowrocket/config.conf")
sr = sr[sr.index("[Rule]") + 1:]
shared = [rule for rule in mh if not rule.startswith("DOMAIN-REGEX,")]
assert shared[:-1] == [rule.replace(RAW + "/", "").replace(".list,", ",") for rule in sr[:-1]]
assert shared[-2:] == ["GEOIP,CN,DIRECT", "MATCH,HK"] and sr[-1] == "FINAL,HK"
assert [rule for rule in shared if rule.startswith("RULE-SET,")] == [
    f"RULE-SET,{name},{target}" for name, target, _, _ in POLICY
]
# DNS must honor the same overlaps as traffic, notably GitHub vs Microsoft.
dns = []
for line in lines("mihomo/config.yaml"):
    entry = re.fullmatch(r"    'rule-set:([A-Za-z,]+)': (.+)", line)
    if entry:
        regions = re.findall(r"#([A-Z]+)", entry[2])
        target = regions[0] if regions else "DIRECT"
        dns.extend((name, target) for name in entry[1].split(","))
assert dns == [(name, target) for name, target, _, _ in POLICY[:-1]]
assert "  nameserver: ['https://1.1.1.1/dns-query#HK']" in lines("mihomo/config.yaml")

assert lines("mihomo/config.yaml").count("    proxy: HK") == len(POLICY)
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
        if kind == "RULE-SET" and keys.intersection(rules[args[0]]):
            return args[0], args[1]
        if kind == "DOMAIN-REGEX" and re.search(args[0], host):
            return kind, args[1]
    return None  # GEOIP and the final fallback require a resolved address.


cases = {
    ("Local", "DIRECT"): "login.tailscale.com printer.local",
    ("Finance", "DIRECT"): "www.eastmoney.com www.sse.com.cn",
    ("Download", "DIRECT"): "dl.google.com release-assets.githubusercontent.com swcdn.apple.com",
    ("OpenAI", "JP"): "chatgpt.com api.openai.com chat.openai.com codex.openai.com cdn.oaistatic.com",
    ("Gemini", "US"): "gemini.google.com aistudio.google.com generativelanguage.googleapis.com",
    ("GitHub", "HK"): "github.com raw.githubusercontent.com api.githubcopilot.com",
    ("Media", "JP"): "www.youtube.com rr1.googlevideo.com www.netflix.com www.disneyplus.com",
    ("Office", "DIRECT"): "www.microsoft.com www.apple.com",
    ("China", "DIRECT"): "www.jd.com www.taobao.com www.google.cn",
    ("Google", "HK"): "www.google.com",
}
for expected, hosts in cases.items():
    for host in hosts.split():
        for profile in [mh, shared]:
            found = match(host, profile)
            assert found == expected, (host, expected, found)
assert match("chatgpt-async-webps-prod-test-1.webpubsub.azure.com", mh) == ("DOMAIN-REGEX", "JP")
print(f"{len(rules)} lists, {sum(map(len, rules.values()))} entries, "
      f"{sum(len(v.split()) for v in cases.values())} domain cases per profile passed.")
