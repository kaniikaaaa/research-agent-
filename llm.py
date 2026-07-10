"""Provider layer so the pipeline runs on either OpenAI or OpenRouter (e.g. tencent/hy3).

The two providers differ in three ways, all hidden behind complete_json():
  - API:            OpenAI uses the Responses API; OpenRouter uses Chat Completions.
  - Web search:     OpenAI has the hosted `web_search` tool; OpenRouter uses the `web` plugin
                    (Exa-based, billed per query). Toggle with WEB_SEARCH=0 to run knowledge-only.
  - Structured out: OpenAI `text.format=json_schema`; OpenRouter `response_format=json_schema`,
                    with a `json_object`-plus-schema-in-prompt fallback for models that refuse it.

Provider is auto-detected: if OPENROUTER_API_KEY is set we use OpenRouter, else OpenAI.
Override with LLM_PROVIDER=openai|openrouter.
"""
import json
import os
import re

from dotenv import load_dotenv
from openai import AsyncOpenAI

# Load .env at import so provider/model constants computed by importers (e.g. research.MODEL,
# evaluated at their import time) already see the configured provider.
load_dotenv()

OPENROUTER_BASE = "https://openrouter.ai/api/v1"


def provider() -> str:
    p = os.getenv("LLM_PROVIDER")
    if p:
        return p.lower()
    return "openrouter" if os.getenv("OPENROUTER_API_KEY") else "openai"


def web_enabled() -> bool:
    return os.getenv("WEB_SEARCH", "1").lower() not in ("0", "false", "no", "off")


def default_model(strong: bool = False) -> str:
    """Model for the bulk research pass, or the (optionally stronger) verify pass."""
    if provider() == "openrouter":
        base = os.getenv("OPENROUTER_MODEL", "tencent/hy3:free")
        return os.getenv("VERIFY_MODEL", base) if strong else base
    if strong:
        return os.getenv("VERIFY_MODEL", "gpt-4.1")
    return os.getenv("OPENAI_MODEL", "gpt-4.1")


def make_client() -> AsyncOpenAI:
    if provider() == "openrouter":
        return AsyncOpenAI(
            base_url=OPENROUTER_BASE,
            api_key=os.getenv("OPENROUTER_API_KEY"),
            default_headers={"HTTP-Referer": "https://github.com/composio-app-research",
                             "X-Title": "Composio App Research"},
        )
    return AsyncOpenAI()  # reads OPENAI_API_KEY


def api_key_present() -> bool:
    return bool(os.getenv("OPENROUTER_API_KEY") if provider() == "openrouter"
                else os.getenv("OPENAI_API_KEY"))


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    m = re.search(r"\{.*\}", text, re.S)  # tolerate code fences / stray prose
    if not m:
        raise ValueError(f"No JSON object in model response: {text[:200]!r}")
    return json.loads(m.group(0))


_OPENAI_WEB_TOOLS = ["web_search", "web_search_preview"]


async def complete_json(client: AsyncOpenAI, system: str, user: str, schema: dict,
                        name: str, model: str, web: bool = True) -> dict:
    """One structured-output call. Returns a schema-shaped dict. Raises on hard failure."""
    web = web and web_enabled()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]

    if provider() == "openai":
        fmt = {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}}
        if not web:
            resp = await client.responses.create(model=model, input=messages, text=fmt)
            return json.loads(resp.output_text)
        last = None
        for tool in _OPENAI_WEB_TOOLS:  # tool name differs across models
            try:
                resp = await client.responses.create(
                    model=model, tools=[{"type": tool}], input=messages, text=fmt)
                return json.loads(resp.output_text)
            except Exception as e:  # noqa: BLE001
                last = e
                if "web_search" not in str(e).lower():
                    raise
        raise last

    # --- OpenRouter (Chat Completions) ---
    # Reasoning models (e.g. tencent/hy3) otherwise spend the whole budget on a reasoning
    # trace and truncate/empty the JSON. Disable reasoning; escalate max_tokens on empty
    # content; fall back to json_object mode if a model rejects strict json_schema.
    base_tokens = int(os.getenv("OPENROUTER_MAX_TOKENS", "4000"))
    extra = {"reasoning": {"enabled": False}}
    if web:  # OpenRouter web plugin (billable; needs account credits)
        extra["plugins"] = [{"id": "web", "max_results": 5}]

    rf_schema = {"type": "json_schema",
                 "json_schema": {"name": name, "strict": True, "schema": schema}}
    rf_object = {"type": "json_object"}
    sys2 = (system + "\n\nReturn ONLY a JSON object conforming to this JSON Schema "
            "(no prose, no markdown fences):\n" + json.dumps(schema))

    use_object = False
    last_err = None
    for mt in (base_tokens, base_tokens * 2, base_tokens * 3):
        rf = rf_object if use_object else rf_schema
        msgs = ([{"role": "system", "content": sys2}, {"role": "user", "content": user}]
                if use_object else messages)
        try:
            resp = await client.chat.completions.create(
                model=model, messages=msgs, extra_body=extra, max_tokens=mt, response_format=rf)
        except Exception as e:  # noqa: BLE001 - API-level error
            last_err = e
            s = str(e).lower()
            if any(k in s for k in ("json_schema", "response_format", "structured", "schema")):
                use_object = True  # model rejects strict schema; switch mode and retry
                continue
            raise  # transient/other -> outer with_retry handles it
        # API call succeeded; parse. Empty OR truncated (unclosed) JSON -> escalate max_tokens.
        content = resp.choices[0].message.content
        if content and content.strip():
            try:
                return _extract_json(content)
            except Exception as e:  # noqa: BLE001 - truncated/invalid JSON
                last_err = e
                continue
        last_err = ValueError("empty content from model")
    raise last_err
