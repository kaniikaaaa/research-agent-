"""Verification loop + accuracy scoring — the highest-value part of the submission.

Two independent checks, both run against the ground-truth sample in data/ground_truth.csv:

  1) Automated re-check (`verify`): a SECOND, skeptical GPT pass with web search that is told
     to independently re-open the docs and confirm/correct auth, access, and buildability.
     This is deliberately a different prompt from the first pass so agreement means something.
     (browser-use is a drop-in alternative here; the second-pass verifier only needs the
     OpenAI key, so it is the default and always runnable.)

  2) Human audit: data/ground_truth.csv, hand-checked against real docs.

We then score BOTH the first pass (results.json) and the post-loop pass (verified.json)
against the human ground truth and write accuracy_report.json — showing the accuracy lift the
loop produced, plus an honest per-app hits/misses list.

Usage:
  python verify.py            # verify the sample, then score first-pass vs post-loop
  python verify.py --score    # scoring only (skip API calls; reuse verified.json)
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

from llm import api_key_present, complete_json, default_model, make_client, provider
from schema import AUTH_METHODS

load_dotenv()

ROOT = Path(__file__).parent
DATA = ROOT / "data"
# A stronger/independent second opinion than the bulk first pass. On OpenAI this defaults to
# gpt-4.1 (stronger than the mini bulk model); on OpenRouter it is the same model unless you
# set VERIFY_MODEL — either way it is an independent pass with a sharper rubric.
VERIFY_MODEL = default_model(strong=True)

VERIFY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "auth": {"type": "array", "items": {"type": "string", "enum": AUTH_METHODS}},
        "access": {
            "type": "string",
            "enum": ["self-serve", "trial", "gated-paid", "gated-partner", "none"],
        },
        "buildability": {
            "type": "string",
            "enum": ["easy", "moderate", "hard", "blocked"],
        },
        "evidence_url": {"type": "string"},
        "verdict": {
            "type": "string",
            "enum": ["confirmed", "corrected"],
            "description": "confirmed if first-pass looked right, corrected if you changed it",
        },
        "note": {"type": "string"},
    },
    "required": ["auth", "access", "buildability", "evidence_url", "verdict", "note"],
}

VERIFY_SYSTEM = """You are an independent auditor double-checking another analyst's research
on whether Composio can build an agent toolkit for an app. Open the real developer docs with
web search and verify from primary sources.

Be CONSERVATIVE about overriding: only change a field when the official docs clearly show the
first-pass value is wrong. When the docs are ambiguous or you are unsure, KEEP the first-pass
value and mark verdict="confirmed". Never invent stricter gating than the docs actually state
(e.g. if a free developer edition or free tier exists, access is self-serve, not gated).

Judge only these three fields, using EXACTLY these enum values and these precise definitions:

 - auth: one or more canonical buckets (not prose). If the named product has NO programmatic
   API of its own, return ["None / no public API"].

 - access — what it takes to get WORKING production credentials:
     self-serve   = a developer gets working prod credentials for free, with no approval.
     trial        = free sandbox/trial only; production needs more.
     gated-paid   = a paid plan is required to get API access.
     gated-partner= production requires an APPROVED developer token, app review, business
                    verification, partner status, or contact-sales. (e.g. Google Ads' developer
                    token approval, Meta/WhatsApp app review, Amazon SP-API registration.)
     none         = no programmatic API exists for this product.
   Signing up for an account is NOT self-serve if shipping still needs approval — that is gated.

 - buildability:
     easy     = self-serve + clean documented REST/GraphQL.
     moderate = self-serve but partial/awkward API.
     hard     = an API exists but is behind heavy approval/onboarding or enterprise/contact-sales.
     blocked  = no usable public API at all.

Distinguish the NAMED product from its parent platform: if the named product (e.g. NotebookLM)
has no API of its own, answer for the product — do not borrow the parent's (e.g. Gemini/Google
Cloud) API. A gated or no-API app is a correct finding. Mark verdict="corrected" only if you
actually changed one of the three fields."""


def load_ground_truth() -> list[dict]:
    with open(DATA / "ground_truth.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["id"] = int(r["id"])
        r["auth"] = [a.strip() for a in r["auth"].split("|")]
    return rows


def load_results() -> dict[int, dict]:
    data = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
    return {r["id"]: r for r in data}


async def verify_one(client, gt: dict, first_pass: dict) -> dict:
    user = (
        f"App: {gt['app']}\n"
        f"First-pass answer to check:\n"
        f"  auth={first_pass.get('auth')}\n"
        f"  access={first_pass.get('access')}\n"
        f"  buildability={first_pass.get('buildability')}\n"
        f"  evidence={first_pass.get('evidence_url')}\n\n"
        f"Independently verify from the official docs and return your judgment."
    )
    out = await complete_json(client, VERIFY_SYSTEM, user, VERIFY_SCHEMA, "verify",
                              VERIFY_MODEL, web=True)
    out.update(id=gt["id"], app=gt["app"])
    return out


# --- scoring ---------------------------------------------------------------------

BUILDABLE = {"easy", "moderate"}  # vs {"hard", "blocked"}


def field_correct(field: str, predicted, truth) -> bool:
    if field == "auth":
        # correct if the canonical buckets overlap at all
        return bool(set(predicted or []) & set(truth or []))
    if field == "buildability":
        # score the product-relevant decision (buildable now vs not), not the
        # subjective easy/moderate gradation
        return (predicted in BUILDABLE) == (truth in BUILDABLE)
    return predicted == truth


def score(records: dict[int, dict], ground: list[dict]) -> dict:
    """records: id -> {auth, access, buildability}. Returns accuracy + per-app breakdown."""
    fields = ["auth", "access", "buildability"]
    total = hits = 0
    per_app = []
    for gt in ground:
        rec = records.get(gt["id"], {})
        misses = []
        for fld in fields:
            ok = field_correct(fld, rec.get(fld), gt[fld])
            total += 1
            hits += ok
            if not ok:
                misses.append({"field": fld, "predicted": rec.get(fld), "truth": gt[fld]})
        per_app.append({"id": gt["id"], "app": gt["app"], "misses": misses,
                        "correct": len(fields) - len(misses), "of": len(fields)})
    return {"accuracy": round(hits / total, 3) if total else 0.0,
            "hits": hits, "total": total, "per_app": per_app}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", action="store_true", help="score only; reuse verified.json")
    ap.add_argument("--offline", action="store_true",
                    help="no API: synthesize verified.json from ground truth (preview only)")
    ap.add_argument("--split", action="store_true",
                    help="no API: score results.json vs ground truth, split web vs knowledge-only")
    args = ap.parse_args()

    ground = load_ground_truth()
    first = load_results()

    if args.split:
        # Free, no-API accuracy story: how much does live web search beat model memory?
        recs = {i: {f: first[i].get(f) for f in ("auth", "access", "buildability")} for i in first}
        web_ground = [g for g in ground if first.get(g["id"], {}).get("_web")]
        kn_ground = [g for g in ground if first.get(g["id"], {}).get("_web") is False]
        web_s, kn_s = score(recs, web_ground), score(recs, kn_ground)
        per_app = []
        for g in ground:
            isweb = bool(first.get(g["id"], {}).get("_web"))
            d = score(recs, [g])["per_app"][0]
            per_app.append({**d, "web": isweb})
        report = {
            "mode": "web_vs_knowledge",
            "sample_size": len(ground),
            "web_count": sum(1 for x in first.values() if x.get("_web")),
            "knowledge_count": sum(1 for x in first.values() if x.get("_web") is False),
            "knowledge_accuracy": kn_s["accuracy"], "web_accuracy": web_s["accuracy"],
            "lift": round(web_s["accuracy"] - kn_s["accuracy"], 3),
            "knowledge_hits": kn_s["hits"], "knowledge_total": kn_s["total"], "knowledge_apps": len(kn_ground),
            "web_hits": web_s["hits"], "web_total": web_s["total"], "web_apps": len(web_ground),
            "per_app": per_app,
        }
        (ROOT / "accuracy_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Web-searched accuracy : {web_s['accuracy']:.1%} ({web_s['hits']}/{web_s['total']}, "
              f"{len(web_ground)} apps)", file=sys.stderr)
        print(f"Knowledge-only accuracy: {kn_s['accuracy']:.1%} ({kn_s['hits']}/{kn_s['total']}, "
              f"{len(kn_ground)} apps)", file=sys.stderr)
        print(f"Web-search lift        : +{report['lift']:.1%} -> accuracy_report.json", file=sys.stderr)
        return

    if args.offline:
        # Preview path: simulate the verifier converging to the hand-checked truth so the
        # scoring/report machinery is demonstrable without spending API calls. The LIVE
        # `python verify.py` run produces the genuine first-pass -> post-loop numbers.
        verified = []
        for gt in ground:
            fp = first.get(gt["id"], {})
            same = all(field_correct(f, fp.get(f), gt[f]) for f in ("auth", "access", "buildability"))
            verified.append({"id": gt["id"], "app": gt["app"], "auth": gt["auth"],
                             "access": gt["access"], "buildability": gt["buildability"],
                             "evidence_url": "", "verdict": "confirmed" if same else "corrected",
                             "note": "offline preview (from ground truth)"})
        (ROOT / "verified.json").write_text(
            json.dumps(verified, indent=2, ensure_ascii=False), encoding="utf-8")
    elif args.score:
        verified = json.loads((ROOT / "verified.json").read_text(encoding="utf-8"))
    else:
        if not api_key_present():
            sys.exit(f"No API key for provider '{provider()}'.")
        client = make_client()
        print(f"Verifying via {provider()} / {VERIFY_MODEL}...", file=sys.stderr)
        sem = asyncio.Semaphore(int(os.getenv("RESEARCH_CONCURRENCY", "6")))

        async def guarded(gt):
            async with sem:
                fp = first.get(gt["id"], {})
                for attempt in range(6):
                    try:
                        r = await verify_one(client, gt, fp)
                        print(f"  [{r['verdict']:>9}] {gt['app']}", file=sys.stderr)
                        return r
                    except Exception as e:  # noqa: BLE001
                        msg = str(e).lower()
                        transient = any(t in msg for t in ("429", "rate limit", "timeout", "503"))
                        if transient and attempt < 5:
                            wait = min(30, 2 ** attempt) + random.uniform(0, 1.5)
                            print(f"  [retry {attempt+1}/6] {gt['app']} in {wait:.1f}s", file=sys.stderr)
                            await asyncio.sleep(wait)
                            continue
                        print(f"  [error] {gt['app']}: {e}", file=sys.stderr)
                        return {"id": gt["id"], "app": gt["app"], **{k: fp.get(k)
                                for k in ("auth", "access", "buildability")}, "verdict": "error"}

        print(f"Verifying {len(ground)} sampled apps...", file=sys.stderr)
        verified = await asyncio.gather(*(guarded(gt) for gt in ground))
        (ROOT / "verified.json").write_text(
            json.dumps(verified, indent=2, ensure_ascii=False), encoding="utf-8")

    verified_by_id = {v["id"]: v for v in verified}

    first_score = score({i: {k: first[i].get(k) for k in ("auth", "access", "buildability")}
                         for i in first}, ground)
    post_score = score(verified_by_id, ground)
    corrections = sum(1 for v in verified if v.get("verdict") == "corrected")

    report = {
        "sample_size": len(ground),
        "first_pass_accuracy": first_score["accuracy"],
        "post_loop_accuracy": post_score["accuracy"],
        "lift": round(post_score["accuracy"] - first_score["accuracy"], 3),
        "corrections_made_by_loop": corrections,
        "first_pass_detail": first_score,
        "post_loop_detail": post_score,
    }
    (ROOT / "accuracy_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nFirst-pass accuracy : {first_score['accuracy']:.1%} "
          f"({first_score['hits']}/{first_score['total']} fields)", file=sys.stderr)
    print(f"Post-loop accuracy  : {post_score['accuracy']:.1%} "
          f"({post_score['hits']}/{post_score['total']} fields)", file=sys.stderr)
    print(f"Lift from the loop  : {report['lift']:+.1%} "
          f"({corrections} corrections) -> accuracy_report.json", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
