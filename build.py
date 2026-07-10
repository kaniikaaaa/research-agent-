"""Render the self-contained case-study page: web/index.html.

Reads the pipeline outputs (results.json, patterns.json, accuracy_report.json), inlines them
into template.html, and stamps provenance so the page shows a "preview vs live" badge honestly.

Usage:
  python build.py                          # uses default repo URL
  REPO_URL=https://github.com/you/x python build.py
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).parent
REPO_URL = os.getenv("REPO_URL", "https://github.com/your-username/composio-app-research")


def load(name: str, default):
    p = ROOT / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    results = load("results.json", [])
    patterns = load("patterns.json", {})
    accuracy = load("accuracy_report.json", {})

    if not results or not patterns:
        raise SystemExit("Run seed.py (or run.py) and analyze.py first — results.json/patterns.json missing.")

    seed = any(r.get("_seed") for r in results)
    if accuracy:
        accuracy["_preview"] = seed  # accuracy shown is the offline/seed demo when data is seeded

    # Knowledge-only rows (no live web search) are less reliable — flag them for the reader.
    web_count = sum(1 for r in results if r.get("_web"))
    knowledge_count = sum(1 for r in results if r.get("_web") is False)
    for r in results:
        if r.get("_web") is False:
            r["needs_review"] = True

    model = next((r.get("_model") for r in results if r.get("_model")), "")
    provider = next((r.get("_provider") for r in results if r.get("_provider")), "")

    data = {
        "provenance": {"seed": seed, "web_count": web_count, "knowledge_count": knowledge_count,
                       "model": model, "provider": provider},
        "results": results,
        "patterns": patterns,
        "accuracy": accuracy or {"sample_size": 0, "first_pass_accuracy": 0, "post_loop_accuracy": 0,
                                 "lift": 0, "corrections_made_by_loop": 0,
                                 "first_pass_detail": {"hits": 0, "total": 0, "per_app": []},
                                 "post_loop_detail": {"hits": 0, "total": 0, "per_app": []}},
    }

    template = (ROOT / "template.html").read_text(encoding="utf-8")
    html = (template
            .replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__REPO__", REPO_URL))

    out_dir = ROOT / "web"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    kind = "PREVIEW (seed)" if seed else f"LIVE ({provider}/{model})"
    acc = (f"web {accuracy.get('web_accuracy', 0):.0%} vs knowledge {accuracy.get('knowledge_accuracy', 0):.0%}"
           if accuracy.get("mode") == "web_vs_knowledge" else "")
    print(f"Wrote web/index.html [{kind}] — {len(results)} apps "
          f"({web_count} web, {knowledge_count} knowledge-only) {acc}")


if __name__ == "__main__":
    main()
