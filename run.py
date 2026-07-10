"""Fan-out driver: research all 100 apps concurrently, cache each, emit results.json.

Design goals:
- Resumable + cheap reruns: every app's result is cached in cache/<id>.json. A rerun only
  hits the API for apps not yet cached (or use --force to redo all).
- Bounded concurrency: a semaphore keeps it to N in-flight so we don't rate-limit ourselves.
- Never let one failure kill the batch: failures are logged and the app is marked so it can
  be retried on the next run.

Usage:
  python run.py                 # research all uncached apps
  python run.py --limit 10      # first 10 (smoke test)
  python run.py --only 41,81    # specific app ids
  python run.py --force         # ignore cache, re-research everything
"""
import argparse
import asyncio
import csv
import json
import os
import random
import sys
from pathlib import Path

from dotenv import load_dotenv

from llm import api_key_present, make_client, provider, web_enabled
from research import MODEL, research_app

load_dotenv()

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
DATA = ROOT / "data"
CONCURRENCY = int(os.getenv("RESEARCH_CONCURRENCY", "6"))
MAX_RETRIES = int(os.getenv("RESEARCH_MAX_RETRIES", "6"))


async def with_retry(coro_factory, label: str):
    """Await coro_factory(), retrying with exponential backoff on 429 / transient errors.

    web_search calls are token-heavy, so low-tier TPM limits throw 429 in bursts. Backoff
    with jitter lets the batch drain smoothly instead of failing half the apps.
    """
    for attempt in range(MAX_RETRIES):
        try:
            return await coro_factory()
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            transient = "429" in msg or "rate limit" in msg or "timeout" in msg or "503" in msg
            if not transient or attempt == MAX_RETRIES - 1:
                raise
            wait = min(30, 2 ** attempt) + random.uniform(0, 1.5)
            print(f"  [retry {attempt+1}/{MAX_RETRIES}] {label} in {wait:.1f}s ({msg[:60]})",
                  file=sys.stderr)
            await asyncio.sleep(wait)


def load_apps() -> list[dict]:
    with open(DATA / "apps.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def cache_path(app_id: str) -> Path:
    return CACHE / f"{app_id}.json"


async def research_one(client, sem, app: dict, force: bool) -> dict:
    cp = cache_path(app["id"])
    if cp.exists() and not force:
        return json.loads(cp.read_text(encoding="utf-8"))

    async with sem:
        base = {"id": int(app["id"]), "app": app["app"], "category": app["category"]}
        try:
            record = await with_retry(
                lambda: research_app(client, app["app"], app["category"], app["hint"]),
                f"{app['id']} {app['app']}")
            out = {**base, **record, "needs_review": float(record.get("confidence", 0)) < 0.6,
                   "error": None, "_provider": provider(), "_model": MODEL,
                   "_web": web_enabled()}
            print(f"  [ok]   {app['id']:>3} {app['app']}", file=sys.stderr)
            # Only cache successes, so failed apps are retried on the next run.
            cp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - we want the batch to survive any failure
            out = {**base, "error": str(e), "needs_review": True}
            print(f"  [FAIL] {app['id']:>3} {app['app']}: {e}", file=sys.stderr)
        return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", type=str, help="comma-separated app ids")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if not api_key_present():
        sys.exit(f"No API key for provider '{provider()}'. Set the key in .env "
                 "(OPENAI_API_KEY or OPENROUTER_API_KEY).")

    CACHE.mkdir(exist_ok=True)
    apps = load_apps()
    if args.only:
        ids = {s.strip() for s in args.only.split(",")}
        apps = [a for a in apps if a["id"] in ids]
    elif args.limit:
        apps = apps[: args.limit]

    client = make_client()
    sem = asyncio.Semaphore(CONCURRENCY)
    print(f"Researching {len(apps)} apps via {provider()} / {MODEL} "
          f"(concurrency={CONCURRENCY})...", file=sys.stderr)

    results = await asyncio.gather(*(research_one(client, sem, a, args.force) for a in apps))
    results.sort(key=lambda r: r["id"])

    (ROOT / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    ok = sum(1 for r in results if not r.get("error"))
    flagged = sum(1 for r in results if r.get("needs_review"))
    print(f"\nDone: {ok}/{len(results)} ok, {flagged} flagged for review -> results.json",
          file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
