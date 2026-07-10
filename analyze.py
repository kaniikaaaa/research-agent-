"""Turn 100 rows into patterns. Reads results.json, writes patterns.json.

The brief's real ask is "insight over rows": which auth dominates, which categories are
self-serve vs gated, the most common blocker, and where the easy wins are vs. what needs
outreach. Everything here feeds the charts and the headline at the top of the page.
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent

# access levels grouped into the two buckets product-ops cares about
SELF_SERVE = {"self-serve", "trial"}
GATED = {"gated-paid", "gated-partner", "none"}


def normalize_blocker(text: str) -> str:
    """Free-text blockers -> a small set of canonical buckets so they cluster.

    The raw model wording varies ("app review", "must be approved", ...), so the
    'most common blocker' chart only means something after this normalization.
    """
    t = (text or "").lower().strip()
    if not t:
        return ""
    # models often fill this field with "none / no blocker" even for buildable apps
    if re.match(r"(none|no\b|n/a|no hard|no significant|no major|not? blocker|minimal)", t):
        return ""
    if re.search(r"no public|no api|no self-serve|sparse doc", t):
        return "No public / self-serve API"
    if re.search(r"review|approv|verification|developer token", t):
        return "App review / approval required"
    if re.search(r"partner|contact.?sales|enterprise|account.?manager|contract", t):
        return "Partner / contact-sales gate"
    if re.search(r"paid plan|paid subscription|api units|paid|business plan", t):
        return "Paid plan required"
    if re.search(r"customer|must be a", t):
        return "Must be an existing customer"
    if re.search(r"cli|library|binary|wrap", t):
        return "CLI/library only — must wrap it"
    if re.search(r"legacy|aging|maintenance", t):
        return "Legacy / aging API"
    if re.search(r"regional|regulat|restrict", t):
        return "Regional / regulatory limits"
    return "Other"


def load() -> list[dict]:
    data = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
    return [r for r in data if not r.get("error")]


def pattern_rows(data: list[dict]) -> list[dict]:
    """Rows the pattern stats are computed on.

    Knowledge-only rows (no live web search) are demonstrably less accurate (see the
    verification section), so if ANY web-verified rows exist we compute patterns on those
    only and note the exclusion. Otherwise (all knowledge-only, or a provider without the
    _web flag) we fall back to every row.
    """
    web = [r for r in data if r.get("_web") is True]
    return web if web else data


def pct(n: int, total: int) -> float:
    return round(100 * n / total, 1) if total else 0.0


def build_patterns(rows: list[dict]) -> dict:
    total = len(rows)

    # --- auth mix (an app can have >1 auth method; dedupe per app) ---
    auth = Counter()
    for r in rows:
        for a in set(r.get("auth", [])):
            auth[a] += 1
    auth_mix = [{"auth": k, "count": v, "pct": pct(v, total)}
                for k, v in auth.most_common()]

    # --- access distribution ---
    access = Counter(r.get("access") for r in rows)
    access_dist = [{"access": k, "count": v, "pct": pct(v, total)}
                   for k, v in access.most_common()]
    self_serve_n = sum(v for k, v in access.items() if k in SELF_SERVE)
    gated_n = sum(v for k, v in access.items() if k in GATED)

    # --- self-serve vs gated by category ---
    by_cat = defaultdict(lambda: {"self_serve": 0, "gated": 0, "total": 0})
    for r in rows:
        c = by_cat[r["category"]]
        c["total"] += 1
        if r.get("access") in SELF_SERVE:
            c["self_serve"] += 1
        else:
            c["gated"] += 1
    category_access = [
        {"category": cat, **vals, "gated_pct": pct(vals["gated"], vals["total"])}
        for cat, vals in sorted(by_cat.items(), key=lambda kv: -kv[1]["gated"] / max(kv[1]["total"], 1))
    ]

    # --- most common blocker (normalized into canonical buckets) ---
    blockers = Counter()
    for r in rows:
        b = normalize_blocker(r.get("main_blocker"))
        if b:
            blockers[b] += 1
    blocker_freq = [{"blocker": k, "count": v} for k, v in blockers.most_common(8)]

    # --- buildability distribution ---
    build = Counter(r.get("buildability") for r in rows)
    buildability_dist = [{"buildability": k, "count": v, "pct": pct(v, total)}
                         for k, v in build.most_common()]

    # --- existing MCP ---
    mcp = Counter(r.get("existing_mcp") for r in rows)
    mcp_dist = [{"existing_mcp": k, "count": v, "pct": pct(v, total)}
                for k, v in mcp.most_common()]

    # --- easy-wins vs outreach quadrant (buildability x access) ---
    quadrant = {"easy_wins": [], "quick_but_gated": [], "hard_self_serve": [], "outreach": []}
    for r in rows:
        easy = r.get("buildability") in {"easy", "moderate"}
        open_ = r.get("access") in SELF_SERVE
        bucket = ("easy_wins" if easy and open_ else
                  "quick_but_gated" if easy and not open_ else
                  "hard_self_serve" if not easy and open_ else "outreach")
        quadrant[bucket].append(r["app"])

    # --- auto-written headline insights ---
    top_auth = auth_mix[0] if auth_mix else {"auth": "n/a", "pct": 0}
    top_blocker = blocker_freq[0] if blocker_freq else {"blocker": "n/a", "count": 0}
    most_gated_cat = category_access[0] if category_access else {"category": "n/a", "gated_pct": 0}
    headlines = [
        f"{top_auth['auth']} is the dominant auth pattern — {top_auth['pct']}% of apps use it.",
        f"{pct(self_serve_n, total)}% of apps are self-serve/trial (buildable now); "
        f"{pct(gated_n, total)}% are gated behind paid plans, partnership, or have no public API.",
        f"The most common blocker is “{top_blocker['blocker']}” "
        f"({top_blocker['count']} apps).",
        f"{most_gated_cat['category']} is the most gated category "
        f"({most_gated_cat['gated_pct']}% gated).",
        f"{len(quadrant['easy_wins'])} apps are easy wins (self-serve + buildable); "
        f"{len(quadrant['outreach'])} need outreach or are blocked.",
    ]

    return {
        "total_apps": total,
        "headlines": headlines,
        "auth_mix": auth_mix,
        "access_dist": access_dist,
        "self_serve_n": self_serve_n,
        "gated_n": gated_n,
        "category_access": category_access,
        "blocker_freq": blocker_freq,
        "buildability_dist": buildability_dist,
        "mcp_dist": mcp_dist,
        "quadrant_counts": {k: len(v) for k, v in quadrant.items()},
        "quadrant": quadrant,
    }


def main() -> None:
    all_rows = load()
    rows = pattern_rows(all_rows)
    patterns = build_patterns(rows)
    patterns["all_apps"] = len(all_rows)
    patterns["excluded_knowledge_only"] = len(all_rows) - len(rows)
    (ROOT / "patterns.json").write_text(
        json.dumps(patterns, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Patterns written to patterns.json")
    for h in patterns["headlines"]:
        print(f"  - {h}")


if __name__ == "__main__":
    main()
