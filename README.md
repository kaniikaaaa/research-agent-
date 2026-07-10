# Composio App-Research Agent

An agent that researches **100 apps** to answer the question Composio asks before building any
toolkit: *what auth does it use, can a developer self-serve credentials, how big is the API,
is there an MCP already, and could we build an agent toolkit for it today?* It then clusters
the results into patterns, verifies a sample against live docs, and renders a single
self-explanatory case-study page.

**Live page:** _deploy and paste your Vercel link here_
**Two-minute read:** the deployed `web/index.html` — patterns → matrix → agent → verification.

---

## How it works

```
data/apps.csv                     100 apps + hint URLs, 10 categories
      │
      ▼
run.py → research.py → llm.py     LLM + live web search + Structured Outputs, one
      │                           schema-valid record per app. Async fan-out, per-app
      │                           cache, resumable, 429 backoff.  → results.json
      ▼
verify.py --split                 Scores a hand-audited sample (data/ground_truth.csv);
      │                           compares web-searched vs knowledge-only accuracy.
      │                                                           → accuracy_report.json
      ▼
analyze.py                        Clusters the web-verified rows into patterns (auth mix,
      │                           gated-by-category, blockers, easy-wins quadrant).
      │                                                           → patterns.json
      ▼
build.py                          Inlines everything into one static page.
                                                                  → web/index.html
```

Every field is a closed enum (see `schema.py`) so the clustering and charts stay honest.

**Provider-swappable (`llm.py`).** Set `OPENAI_API_KEY` to use OpenAI (Responses API + hosted
`web_search`), or `OPENROUTER_API_KEY` to use OpenRouter (Chat Completions + web plugin, e.g.
`tencent/hy3`). Auto-detected; force with `LLM_PROVIDER`. `WEB_SEARCH=0` runs knowledge-only.

**This deploy** was produced with `tencent/hy3:free` via OpenRouter. The free web-search budget
covered **67/100** apps; the remaining **33** are knowledge-only (flagged ⚑, excluded from the
pattern stats). The accuracy check quantifies exactly why that matters: **web-searched rows are
80% accurate vs 53% for knowledge-only** on the human-audited sample.

---

## Quick start (live run — needs an OpenAI key)

```bash
pip install -r requirements.txt
cp .env.example .env          # add OPENAI_API_KEY (and optionally OPENAI_MODEL)

python run.py                 # research all 100 apps      -> results.json
python verify.py              # verify a sample + score    -> accuracy_report.json
python analyze.py             # cluster patterns           -> patterns.json
python build.py               # render the page            -> web/index.html
```

`run.py` caches every app in `cache/<id>.json`, so a second run is near-instant and only
re-hits the API for apps that failed. Useful flags:

```bash
python run.py --limit 10      # smoke test on the first 10
python run.py --only 41,81    # re-research specific apps
python run.py --force         # ignore cache, redo everything
```

## Offline preview (no API key)

The repo ships with a knowledge-seeded baseline so you can see and deploy the page immediately.
The page shows a **"preview data"** badge until a live run replaces it.

```bash
python seed.py                # knowledge baseline         -> results.json (marked _seed)
python analyze.py
python verify.py --offline    # demo the scoring machinery -> accuracy_report.json
python build.py
```

## Deploy to Vercel

The deliverable is a single static file. From the repo root:

```bash
cd web
npx vercel --prod             # or drag the web/ folder into vercel.com
```

---

## Verification methodology (the part that matters most)

Accuracy is measured against **`data/ground_truth.csv`** — a 22-app sample hand-checked against
live docs (calibrators like Stripe/GitHub/Notion + the known-hard cluster like PitchBook,
WhatsApp Business, Amazon SP-API). Scoring is on `auth / access / buildability`; buildability is
scored at the decision-relevant granularity (buildable vs blocked), auth on bucket overlap.

`python verify.py --split` (no API, free) then answers the question that matters: **does live
web search actually make the agent more accurate?** It splits the sample by whether each app
was web-searched, and writes `accuracy_report.json` with a per-app hits/misses list. On this
run: **web-searched 80% vs knowledge-only 53% (+27 pts)** — the case for grounding, in numbers.

`verify.py` (no `--split`) additionally runs an independent second LLM pass over the sample and
scores first-pass → post-loop, for when you have web budget for the whole set. `--offline`
synthesizes a preview from ground truth so the scoring is demonstrable with no API spend.

## Where the agent needs a human (honesty)

- **Thin-docs / obscure apps** (fanbasis, iPayX, Paygent, higgsfield, Waterfall.io) — flagged
  low-confidence; a human makes the final call.
- **"No API, but there's a CLI"** (Sherlock, Mermaid CLI) — buildable by wrapping a binary; the
  model tends to over/under-call these.
- **"Self-serve to sign up, gated to ship"** (Google Ads dev token, Pinterest, Amazon SP-API) —
  the account-access vs production-access nuance needs a human eye.

A gated or no-API app identified with evidence is a **correct finding**, not a failure.

---

## Repo layout

| File | Role |
|------|------|
| `data/apps.csv` | the 100 apps (source of truth for the run) |
| `data/ground_truth.csv` | hand-verified sample for accuracy scoring |
| `schema.py` | structured-output schema + closed enums |
| `research.py` / `run.py` | the research agent + async fan-out + cache |
| `verify.py` | second-pass verification + accuracy scoring |
| `analyze.py` | pattern clustering → `patterns.json` |
| `seed.py` | knowledge-seeded baseline for offline preview |
| `build.py` | renders `web/index.html` |
| `template.html` | the page template (charts + table + verification) |

## Notes

- Only `OPENAI_API_KEY` is required. `OPENAI_MODEL` defaults to `gpt-4.1` (any Responses-API
  model with `web_search` works).
- Concurrency is set by `RESEARCH_CONCURRENCY` (default 6).
- Optional boosters, off by default so they never block a run: **Composio SDK/MCP** (dogfooding
  Composio's own web-search/scrape toolkits) and **browser-use** (a real browser verification
  pass). See `requirements.txt`.
