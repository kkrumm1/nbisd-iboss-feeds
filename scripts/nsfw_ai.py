#!/usr/bin/env python3
"""Build NBISD's "not safe AI" domain feed for iboss.

Sources:
  - tbpatj/blocklists tagged review files (category "nsfw": AI porn/undress/nudify/companion sites)
  - nullgen-inc/ai-blocklist vendor catalog (selected companion / NSFW-chat / humanizer vendors)
Output: nsfw_ai_domains.txt (one domain per line).
Safety: protected list (approved/class tools, big platforms), public-suffix filter,
minimum size, and a 10% change guard (FORCE=1 overrides). Exits non-zero and writes
nothing if a check fails, so iboss keeps the last good list.
"""
import csv
import io
import os
import re
import sys

import requests

TBPATJ = "https://raw.githubusercontent.com/tbpatj/blocklists/main/lists/new-domains-run{}-tagged.tsv"
TBPATJ_RUNS = range(1, 21)          # runs that exist are used; missing ones (404) are skipped
NULLGEN = "https://raw.githubusercontent.com/nullgen-inc/ai-blocklist/main/lists/vendors.json"
NULLGEN_VENDORS = {                 # vendor names (as in vendors.json) that are companion / NSFW chat / humanizer
    "Candy AI", "Chai", "Character.AI", "Janitor AI", "Kindroid", "Nomi", "Replika",
    "Talkie", "NovelAI", "Civitai", "Undetectable AI",
}
PSL = "https://raw.githubusercontent.com/publicsuffix/list/main/public_suffix_list.dat"
OUT = "nsfw_ai_domains.txt"
MINIMUM = 1500
MAX_CHANGE = 0.10
DOMAIN_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
PROTECTED = {  # never list these or anything under them
    "google.com", "googleapis.com", "gstatic.com", "googleusercontent.com", "youtube.com",
    "gemini.google.com", "openai.com", "chatgpt.com", "oaiusercontent.com", "anthropic.com",
    "claude.ai", "microsoft.com", "bing.com", "office.com", "live.com", "apple.com", "icloud.com",
    "amazonaws.com", "cloudfront.net", "cloudflare.com", "github.com", "github.io",
    "githubusercontent.com", "nbisd.org", "classlink.com", "instructure.com", "magicschool.ai",
    "khanacademy.org", "khanmigo.ai", "canva.com", "quizlet.com", "brisk.com", "briskteaching.com",
    "diffit.me", "schoolai.com", "curipod.com", "eduaide.ai", "gauthmath.com", "gauth.com",
    "solvely.ai", "questionai.com", "elevenlabs.io", "voicemod.net", "adobe.com", "facebook.com",
    "instagram.com", "tiktok.com", "x.com", "twitter.com", "reddit.com", "discord.com",
    "huggingface.co", "replicate.com", "vercel.app", "netlify.app", "web.app", "firebaseapp.com",
    "pages.dev", "workers.dev", "updatestar.com", "iboss.com", "ibosscloud.com",
}


def get(url):
    r = requests.get(url, timeout=60, headers={"User-Agent": "nbisd-feed-bot"})
    return r


def protected(d):
    return any(d == p or d.endswith("." + p) for p in PROTECTED)


def public_suffixes():
    sufs = set()
    r = get(PSL)
    if r.status_code == 200:
        for line in r.text.splitlines():
            line = line.strip().lower()
            if line and not line.startswith("//"):
                sufs.add(line.lstrip("*.!"))
    return sufs


def main():
    domains = set()
    runs = 0
    for n in TBPATJ_RUNS:
        r = get(TBPATJ.format(n))
        if r.status_code != 200:
            continue
        runs += 1
        for row in csv.reader(io.StringIO(r.text), delimiter="\t"):
            if len(row) >= 2 and row[1].strip().lower() == "nsfw":
                domains.add(row[0].strip().lower().rstrip("."))
    print(f"tbpatj: {runs} tagged files, {len(domains)} nsfw domains")
    if runs == 0:
        sys.exit("tbpatj tagged files unavailable - keeping old feed")

    r = get(NULLGEN)
    if r.status_code == 200:
        n0 = len(domains)
        data = r.json()
        vendors = data.get("vendors", []) if isinstance(data, dict) else data
        for v in vendors:
            if not isinstance(v, dict):
                continue
            if v.get("name") in NULLGEN_VENDORS:
                for h in [v.get("mainDomain")] + list(v.get("hosts") or []):
                    if h:
                        domains.add(h.strip().lower().rstrip("."))
        print(f"nullgen: +{len(domains) - n0} companion/NSFW vendor hosts")
    else:
        print(f"nullgen unavailable (HTTP {r.status_code}) - continuing without it")

    sufs = public_suffixes()
    keep = sorted(d for d in domains if DOMAIN_RE.match(d) and not protected(d) and d not in sufs)
    print(f"after filters: {len(keep)} (dropped {len(domains) - len(keep)})")
    if len(keep) < MINIMUM:
        sys.exit(f"only {len(keep)} domains - keeping old feed")
    if os.path.exists(OUT) and os.environ.get("FORCE") != "1":
        old = sum(1 for x in open(OUT) if x.strip() and not x.startswith("#"))
        if old and abs(len(keep) - old) / old > MAX_CHANGE:
            sys.exit(f"{old} -> {len(keep)} (>10%) - keeping old feed; rerun with force")
    with open(OUT, "w") as f:
        f.write("\n".join(keep) + "\n")
    print(f"wrote {OUT}: {len(keep)}")


if __name__ == "__main__":
    main()
