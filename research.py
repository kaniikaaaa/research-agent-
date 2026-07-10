"""The research node: one app in, one structured record out.

Uses the OpenAI Responses API with the built-in `web_search` tool so the model reads live
docs, and Structured Outputs so it always returns the schema.APP_SCHEMA shape. This is the
single unit the fan-out in run.py calls 100 times.
"""
from openai import AsyncOpenAI

from llm import complete_json, default_model
from schema import APP_SCHEMA

MODEL = default_model()

SYSTEM = """You are a developer-relations analyst for Composio, a platform that turns apps
into tools/MCP servers that AI agents can call. For a given app you decide whether Composio
could build an agent toolkit for it, and how hard that would be.

Rules:
- Use web search. Prefer the app's official developer/API docs as evidence.
- Report what is TRUE, not what is convenient. A gated or no-API app is a valid, correct
  finding — say so plainly with the blocker.
- Answer for the NAMED product, not its parent platform: if the product itself has no API
  (e.g. NotebookLM), say so even if the parent company (e.g. Google Cloud/Gemini) has APIs.
- Only claim an existing MCP if you actually find one; otherwise existing_mcp="none" (or
  "unknown" if you genuinely could not tell).
- evidence_url must be a real docs/article URL you relied on.
- Be calibrated: lower `confidence` for apps with thin or ambiguous docs.

Use these PRECISE definitions for `access` — this is about getting WORKING production creds:
  self-serve    = a developer gets working production credentials for free, no approval.
  trial         = free sandbox/trial only; production needs more.
  gated-paid    = a paid plan is required to get API access.
  gated-partner = production requires an APPROVED developer token, app review, business
                  verification, partner status, being an existing customer, or contact-sales.
                  (e.g. Google Ads developer-token approval, Meta/WhatsApp app review, Amazon
                  SP-API registration, LinkedIn Marketing API approval, Brex/Ramp customer-only.)
  none          = no programmatic API exists for this product.
Signing up for an account is NOT self-serve if actually shipping still needs approval.

And for `buildability`:
  easy=self-serve + clean REST/GraphQL; moderate=self-serve but partial/awkward;
  hard=an API exists but behind heavy approval/onboarding or enterprise/contact-sales;
  blocked=no usable public API. If access is gated-partner, buildability is usually hard.
If there is no public API: access="none", api_breadth="none", buildability="blocked",
main_blocker="No public API"."""

USER_TMPL = """App: {app}
Category (given): {category}
Hint / likely docs domain: {hint}

Research this app and fill every field. Focus on: auth method(s), whether a developer can
self-serve credentials vs. it being gated (paid plan / partner / app-review / contact-sales),
the public API surface (REST/GraphQL and roughly how broad), any existing MCP server, and the
main blocker to building an agent toolkit today."""


async def research_app(client: AsyncOpenAI, app: str, category: str, hint: str) -> dict:
    """Return a schema-valid dict for one app. Raises on API error (caller handles)."""
    user = USER_TMPL.format(app=app, category=category, hint=hint)
    return await complete_json(client, SYSTEM, user, APP_SCHEMA, "app_research", MODEL, web=True)
