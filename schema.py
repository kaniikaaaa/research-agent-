"""Shared schema + enums for the app-research pipeline.

The APP_SCHEMA is passed to the OpenAI Responses API as a Structured Output so every
app comes back with exactly the same fields and enum values. Keeping the enums small and
closed is what lets the analysis step (analyze.py) cluster cleanly and the charts stay honest.
"""

# --- Closed enums (the backbone of every chart) ---------------------------------

ACCESS_LEVELS = [
    "self-serve",     # dev can get working credentials for free, immediately
    "trial",          # free trial / sandbox, but time- or feature-limited
    "gated-paid",     # requires a paid plan to get API access
    "gated-partner",  # requires partnership / app review / contact-sales / admin approval
    "none",           # no public/programmatic API exists
]

API_BREADTH = ["none", "narrow", "moderate", "broad"]

EXISTING_MCP = ["official", "community", "none", "unknown"]

BUILDABILITY = ["easy", "moderate", "hard", "blocked"]

# Canonical auth buckets — the model may return one or more.
AUTH_METHODS = [
    "OAuth2",
    "API key",
    "Personal access token",
    "Basic auth",
    "JWT / signed request",
    "Session / cookie",
    "None / no public API",
    "Other",
]


# --- OpenAI Structured Output JSON schema ---------------------------------------

APP_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "one_liner": {
            "type": "string",
            "description": "One line: what the app does. Max ~15 words.",
        },
        "auth": {
            "type": "array",
            "items": {"type": "string", "enum": AUTH_METHODS},
            "description": "Auth method(s) a developer uses to call the API.",
        },
        "auth_detail": {
            "type": "string",
            "description": "Short specifics, e.g. 'OAuth2 auth-code; also private-app tokens'.",
        },
        "access": {
            "type": "string",
            "enum": ACCESS_LEVELS,
            "description": "Can a developer self-serve credentials, or is it gated?",
        },
        "access_notes": {
            "type": "string",
            "description": "Why this access level — plan required, approval, review, etc.",
        },
        "api_surface": {
            "type": "string",
            "description": "REST / GraphQL / SDK-only, and roughly how broad.",
        },
        "api_breadth": {"type": "string", "enum": API_BREADTH},
        "existing_mcp": {
            "type": "string",
            "enum": EXISTING_MCP,
            "description": "Does an MCP server already exist for this app?",
        },
        "existing_mcp_detail": {
            "type": "string",
            "description": "Name/source of the MCP if one exists, else empty.",
        },
        "buildability": {
            "type": "string",
            "enum": BUILDABILITY,
            "description": "Could Composio build an agent toolkit for this today?",
        },
        "main_blocker": {
            "type": "string",
            "description": "The single biggest blocker if not 'easy', else empty string.",
        },
        "evidence_url": {
            "type": "string",
            "description": "The docs/article URL that backs these answers.",
        },
        "confidence": {
            "type": "number",
            "description": "Model self-rated confidence 0.0-1.0.",
        },
    },
    "required": [
        "one_liner", "auth", "auth_detail", "access", "access_notes",
        "api_surface", "api_breadth", "existing_mcp", "existing_mcp_detail",
        "buildability", "main_blocker", "evidence_url", "confidence",
    ],
}

# Fields the accuracy scorer compares against ground truth (the ones that matter for
# a build decision). Keeping this list explicit keeps the accuracy number meaningful.
SCORED_FIELDS = ["auth", "access", "buildability"]
