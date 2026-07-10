"""Knowledge-seeded baseline dataset -> results.json.

This is a BOOTSTRAP so the page renders and deploys before the live agent runs. Each record
is marked "_seed": true; run.py's real (web-searched, cited) output replaces these and drops
the flag, which flips the "preview data" badge off on the page.

Values here are the author's own hand-research baseline. They are ALSO useful as a sanity
check: the live agent's answers can be diffed against this to spot drift.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).parent

AUTH = {
    "O": "OAuth2", "K": "API key", "P": "Personal access token", "B": "Basic auth",
    "J": "JWT / signed request", "S": "Session / cookie", "N": "None / no public API",
    "X": "Other",
}

# id: (auth, access, breadth, mcp, buildability, confidence, one_liner, api_surface, blocker, evidence)
D = {
    # --- CRM and Sales ---
    1: ("O", "self-serve", "broad", "community", "easy", 0.95, "Enterprise CRM and sales cloud.", "REST + SOAP + Bulk + GraphQL, very broad", "", "https://developer.salesforce.com/docs"),
    2: ("OP", "self-serve", "broad", "official", "easy", 0.95, "CRM and marketing platform for SMBs.", "REST, broad; private-app tokens", "", "https://developers.hubspot.com"),
    3: ("KO", "self-serve", "broad", "community", "easy", 0.9, "Sales-focused CRM and pipeline tool.", "REST v1/v2, broad", "", "https://developers.pipedrive.com"),
    4: ("OK", "self-serve", "moderate", "community", "easy", 0.85, "Modern, flexible CRM for startups.", "REST, moderate", "", "https://developers.attio.com"),
    5: ("K", "self-serve", "moderate", "none", "easy", 0.8, "Open-source CRM you can self-host.", "GraphQL + REST, moderate", "", "https://twenty.com/developers"),
    6: ("O", "self-serve", "moderate", "none", "moderate", 0.75, "Low-code work/CRM platform (legacy).", "REST, moderate; aging API", "Legacy API, limited maintenance", "https://developers.podio.com"),
    7: ("O", "self-serve", "broad", "community", "easy", 0.85, "CRM within the Zoho suite.", "REST v6, broad", "", "https://www.zoho.com/crm/developer/docs/api"),
    8: ("K", "self-serve", "moderate", "community", "easy", 0.85, "Inside-sales CRM with calling.", "REST, moderate", "", "https://developer.close.com"),
    9: ("K", "self-serve", "moderate", "none", "easy", 0.8, "Google-Workspace-native CRM.", "REST, moderate", "", "https://developer.copper.com"),
    10: ("OK", "gated-partner", "moderate", "none", "hard", 0.65, "CRM/deal platform for capital markets (Intapp).", "REST, moderate; enterprise", "Enterprise-only; credentials via admin", "https://api.docs.dealcloud.com"),
    # --- Support and Helpdesk ---
    11: ("OKB", "self-serve", "broad", "community", "easy", 0.9, "Customer support and ticketing suite.", "REST, broad", "", "https://developer.zendesk.com"),
    12: ("OP", "self-serve", "broad", "official", "easy", 0.9, "Customer messaging and support.", "REST, broad", "", "https://developers.intercom.com"),
    13: ("KB", "self-serve", "broad", "community", "easy", 0.85, "Cloud helpdesk by Freshworks.", "REST v2, broad", "", "https://developers.freshdesk.com"),
    14: ("KO", "self-serve", "broad", "none", "easy", 0.85, "Shared inbox and team email.", "REST, broad", "", "https://dev.frontapp.com"),
    15: ("K", "self-serve", "moderate", "none", "moderate", 0.7, "B2B support platform (Slack-native).", "REST, moderate", "API available on paid plans", "https://docs.usepylon.com"),
    16: ("K", "trial", "moderate", "none", "moderate", 0.7, "Multichannel helpdesk software.", "REST v3, moderate", "", "https://www.liveagent.com/api-documentation"),
    17: ("K", "self-serve", "moderate", "none", "easy", 0.75, "Developer-first B2B support tool.", "GraphQL, moderate", "", "https://www.plain.com/docs"),
    18: ("OK", "self-serve", "broad", "none", "easy", 0.85, "Simple help desk and shared inbox.", "REST (Mailbox API v2), broad", "", "https://developer.helpscout.com"),
    19: ("OB", "self-serve", "moderate", "none", "easy", 0.8, "Helpdesk built for ecommerce.", "REST, moderate", "", "https://developers.gorgias.com"),
    20: ("KB", "gated-partner", "moderate", "none", "hard", 0.6, "Enterprise customer service platform.", "REST, moderate; enterprise", "Enterprise account required for API", "https://developer.gladly.com"),
    # --- Communications and Messaging ---
    21: ("O", "self-serve", "broad", "community", "easy", 0.95, "Team chat and collaboration.", "Web API, broad", "", "https://api.slack.com"),
    22: ("KB", "self-serve", "broad", "community", "easy", 0.95, "Programmable voice, SMS, messaging.", "REST, very broad", "", "https://www.twilio.com/docs"),
    23: ("O", "self-serve", "moderate", "none", "easy", 0.8, "Team messaging in the Zoho suite.", "REST, moderate", "", "https://www.zoho.com/cliq/help/restapi"),
    24: ("O", "self-serve", "broad", "community", "moderate", 0.8, "Lark/Feishu collaboration suite.", "REST (tenant/app tokens), broad", "", "https://open.larksuite.com/document"),
    25: ("K", "gated-paid", "moderate", "none", "moderate", 0.6, "Free team chat (Slack alternative).", "REST, moderate", "API on paid plans", "https://pumble.com/developers/api"),
    26: ("OK", "self-serve", "broad", "community", "easy", 0.9, "Voice/text community chat.", "REST + Gateway, broad", "", "https://discord.com/developers/docs"),
    27: ("K", "self-serve", "broad", "community", "easy", 0.9, "Messaging app with a Bot API.", "Bot API + MTProto, broad", "", "https://core.telegram.org/bots/api"),
    28: ("O", "gated-partner", "broad", "none", "hard", 0.85, "Business messaging on WhatsApp.", "Cloud API (Graph), broad", "Meta app review + business verification", "https://developers.facebook.com/docs/whatsapp"),
    29: ("KO", "trial", "moderate", "none", "easy", 0.8, "Cloud call center / business phone.", "REST, moderate", "", "https://developer.aircall.io"),
    30: ("KJ", "self-serve", "broad", "none", "easy", 0.85, "Communications APIs (ex-Nexmo).", "REST, broad", "", "https://developer.vonage.com"),
    # --- Marketing, Ads, Email and Social ---
    31: ("O", "gated-partner", "broad", "none", "hard", 0.85, "Google's advertising platform.", "REST/gRPC, broad", "Developer token must be approved", "https://developers.google.com/google-ads"),
    32: ("O", "gated-partner", "broad", "none", "hard", 0.8, "Advertising across Meta apps.", "Graph/Marketing API, broad", "App review + business verification", "https://developers.facebook.com/docs/marketing-apis"),
    33: ("O", "gated-partner", "broad", "none", "hard", 0.8, "Advertising on LinkedIn.", "REST, broad", "Marketing Developer Platform approval", "https://learn.microsoft.com/linkedin/marketing"),
    34: ("OK", "self-serve", "broad", "community", "moderate", 0.75, "All-in-one agency marketing/CRM.", "REST v2, broad", "", "https://highlevel.stoplight.io"),
    35: ("OK", "self-serve", "broad", "community", "easy", 0.9, "Email marketing and automation.", "REST (Marketing API v3), broad", "", "https://mailchimp.com/developer"),
    36: ("KO", "self-serve", "broad", "community", "easy", 0.85, "Ecommerce email/SMS marketing.", "REST, broad", "", "https://developers.klaviyo.com"),
    37: ("K", "self-serve", "moderate", "none", "moderate", 0.65, "All-in-one funnel/marketing builder.", "REST, moderate", "", "https://developer.systeme.io"),
    38: ("O", "self-serve", "moderate", "none", "moderate", 0.7, "Visual discovery / social platform.", "REST v5, moderate", "Scaled access needs app review", "https://developers.pinterest.com"),
    39: ("O", "gated-partner", "moderate", "none", "moderate", 0.65, "Meta's text-based social app.", "Graph-based Threads API, moderate", "Meta app + review", "https://developers.facebook.com/docs/threads"),
    40: ("K", "self-serve", "broad", "community", "easy", 0.9, "Transactional and marketing email.", "REST v3, broad", "", "https://docs.sendgrid.com"),
    # --- Ecommerce ---
    41: ("OK", "self-serve", "broad", "community", "easy", 0.95, "Hosted ecommerce platform.", "REST + GraphQL Admin, very broad", "", "https://shopify.dev/docs/api"),
    42: ("KB", "self-serve", "broad", "community", "easy", 0.85, "WordPress ecommerce plugin.", "REST, broad", "", "https://woocommerce.com/document/woocommerce-rest-api"),
    43: ("OK", "self-serve", "broad", "none", "easy", 0.85, "SaaS ecommerce for growing brands.", "REST + GraphQL, broad", "", "https://developer.bigcommerce.com"),
    44: ("O", "gated-partner", "broad", "none", "hard", 0.65, "Salesforce's enterprise commerce.", "REST (SCAPI/OCAPI), broad", "Enterprise; account-manager provisioning", "https://developer.salesforce.com/docs/commerce"),
    45: ("OP", "self-serve", "broad", "none", "moderate", 0.75, "Adobe/Magento commerce platform.", "REST + GraphQL, broad", "Adobe Commerce edition is paid; OSS self-host", "https://developer.adobe.com/commerce"),
    46: ("OK", "self-serve", "moderate", "none", "moderate", 0.7, "Website builder with commerce.", "REST, moderate", "Commerce APIs need a paid plan", "https://developers.squarespace.com"),
    47: ("OK", "self-serve", "moderate", "none", "easy", 0.75, "Ecommerce widget for any site.", "REST, moderate", "", "https://api-docs.ecwid.com"),
    48: ("OK", "self-serve", "narrow", "none", "easy", 0.8, "Sell digital products/downloads.", "REST, narrow-moderate", "", "https://help.gumroad.com/article/280-gumroad-api"),
    49: ("OJ", "gated-partner", "broad", "none", "hard", 0.8, "Amazon marketplace seller APIs.", "REST (SP-API), broad", "SP-API registration + role approval", "https://developer-docs.amazon.com/sp-api"),
    50: ("N", "none", "none", "none", "blocked", 0.5, "Creator payments/checkout platform.", "No public developer API found", "No public API", "https://fanbasis.com"),
    # --- Data, SEO and Scraping ---
    51: ("KB", "self-serve", "broad", "community", "easy", 0.8, "SEO/SERP data APIs.", "REST, broad", "Pay-as-you-go (prepaid credit)", "https://docs.dataforseo.com"),
    52: ("K", "gated-paid", "moderate", "none", "moderate", 0.7, "SEO software with an API.", "REST, moderate", "API access on paid plans", "https://seranking.com/api.html"),
    53: ("K", "gated-paid", "moderate", "none", "moderate", 0.75, "Backlink/SEO toolset.", "REST (API v3), moderate", "Paid subscription + API units", "https://ahrefs.com/api"),
    54: ("K", "trial", "moderate", "none", "easy", 0.7, "No-code / API web scraper.", "REST, moderate", "", "https://docs.mrscraper.com"),
    55: ("KO", "self-serve", "broad", "official", "easy", 0.85, "Web scraping/automation cloud.", "REST, broad", "", "https://docs.apify.com"),
    56: ("K", "self-serve", "moderate", "official", "easy", 0.85, "LLM-ready web crawling/scraping API.", "REST, moderate", "", "https://docs.firecrawl.dev"),
    57: ("KB", "gated-paid", "broad", "official", "moderate", 0.7, "Proxy network + web-data platform.", "REST, broad", "Paid; some products need KYC", "https://docs.brightdata.com"),
    58: ("N", "self-serve", "none", "none", "moderate", 0.7, "OSS CLI to hunt usernames.", "CLI tool, no hosted API", "CLI/library only — must wrap the binary", "https://github.com/sherlock-project/sherlock"),
    59: ("N", "gated-partner", "none", "none", "hard", 0.5, "Contact/company intelligence.", "No documented public API", "Contact-sales; no public API", "https://waterfall.io"),
    60: ("K", "gated-paid", "narrow", "none", "hard", 0.6, "Data enrichment / GTM automation.", "HTTP API + webhooks only, on paid plans", "No general public REST API", "https://www.clay.com"),
    # --- Developer, Infra and Data platforms ---
    61: ("OP", "self-serve", "broad", "official", "easy", 0.95, "Code hosting and collaboration.", "REST + GraphQL, very broad", "", "https://docs.github.com/rest"),
    62: ("KO", "self-serve", "broad", "official", "easy", 0.9, "Frontend cloud / deployments.", "REST, broad", "", "https://vercel.com/docs/rest-api"),
    63: ("KO", "self-serve", "broad", "community", "easy", 0.85, "Web hosting and deploy platform.", "REST, broad", "", "https://docs.netlify.com/api"),
    64: ("KB", "self-serve", "broad", "official", "easy", 0.9, "Edge network, DNS, security.", "REST (API v4), very broad", "", "https://developers.cloudflare.com/api"),
    65: ("KP", "self-serve", "broad", "official", "easy", 0.85, "Open-source Postgres backend.", "Management API + auto REST, broad", "", "https://supabase.com/docs"),
    66: ("KB", "self-serve", "moderate", "community", "moderate", 0.75, "Graph database platform (Aura).", "HTTP/REST + Bolt, moderate", "", "https://neo4j.com/docs"),
    67: ("OJB", "trial", "broad", "community", "moderate", 0.75, "Cloud data warehouse.", "SQL REST API, broad", "", "https://docs.snowflake.com/en/developer-guide/sql-api"),
    68: ("KP", "self-serve", "broad", "official", "easy", 0.85, "Managed MongoDB cloud.", "Admin API + Data API, broad", "", "https://www.mongodb.com/docs/atlas/api"),
    69: ("K", "self-serve", "broad", "community", "easy", 0.9, "Monitoring and observability.", "REST, broad (needs API + app key)", "", "https://docs.datadoghq.com/api"),
    70: ("OK", "self-serve", "broad", "official", "easy", 0.85, "Error tracking and monitoring.", "REST, broad", "", "https://docs.sentry.io/api"),
    # --- Productivity and Project Management ---
    71: ("OP", "self-serve", "broad", "official", "easy", 0.9, "Docs, wiki, and databases.", "REST, broad", "", "https://developers.notion.com"),
    72: ("OP", "self-serve", "broad", "community", "easy", 0.9, "Spreadsheet-database hybrid.", "REST, broad", "", "https://airtable.com/developers/web/api/introduction"),
    73: ("OK", "self-serve", "broad", "official", "easy", 0.9, "Issue tracking for software teams.", "GraphQL, broad", "", "https://developers.linear.app"),
    74: ("OKB", "self-serve", "broad", "official", "easy", 0.9, "Atlassian issue/project tracker.", "REST, broad", "", "https://developer.atlassian.com/cloud/jira"),
    75: ("OP", "self-serve", "broad", "community", "easy", 0.9, "Work and project management.", "REST, broad", "", "https://developers.asana.com"),
    76: ("OK", "self-serve", "broad", "community", "easy", 0.85, "Work OS / project boards.", "GraphQL, broad", "", "https://developer.monday.com"),
    77: ("OP", "self-serve", "broad", "community", "easy", 0.85, "Project management / docs / tasks.", "REST v2, broad", "", "https://clickup.com/api"),
    78: ("K", "self-serve", "moderate", "none", "easy", 0.8, "Docs that act like apps.", "REST, moderate", "", "https://coda.io/developers/apis/v1"),
    79: ("OK", "self-serve", "broad", "none", "easy", 0.85, "Work management / sheets.", "REST, broad", "", "https://smartsheet.redoc.ly"),
    80: ("OP", "self-serve", "moderate", "none", "easy", 0.85, "Time tracking and invoicing.", "REST v2, moderate", "", "https://help.getharvest.com/api-v2"),
    # --- Finance and Fintech ---
    81: ("K", "self-serve", "broad", "official", "easy", 0.95, "Payments and financial infra.", "REST, very broad", "", "https://stripe.com/docs/api"),
    82: ("K", "self-serve", "broad", "community", "moderate", 0.8, "Bank-account data / open banking.", "REST, broad", "Production access needs approval", "https://plaid.com/docs"),
    83: ("KJ", "self-serve", "broad", "community", "moderate", 0.8, "Crypto exchange APIs.", "REST + WebSocket, broad", "Regional/regulatory restrictions", "https://binance-docs.github.io/apidocs"),
    84: ("N", "gated-partner", "narrow", "none", "blocked", 0.45, "Payment gateway (NMI-powered).", "Partner/contract-gated", "Partner/contract-gated (NMI)", "https://www.paygent.co.jp"),
    85: ("N", "gated-partner", "narrow", "none", "blocked", 0.4, "AI payments platform.", "Sparse public docs", "Sparse docs; likely partner-gated", "https://ipayx.ai/docs"),
    86: ("O", "self-serve", "broad", "community", "moderate", 0.8, "Accounting for SMBs (Intuit).", "REST, broad", "Production app needs review", "https://developer.intuit.com"),
    87: ("O", "self-serve", "broad", "community", "moderate", 0.8, "Cloud accounting software.", "REST, broad", "", "https://developer.xero.com"),
    88: ("OK", "gated-paid", "moderate", "none", "moderate", 0.7, "Corporate cards and spend.", "REST, moderate", "Must be a Brex customer", "https://developer.brex.com"),
    89: ("OK", "gated-paid", "moderate", "none", "moderate", 0.7, "Corporate cards and finance ops.", "REST, moderate", "Must be a Ramp customer", "https://docs.ramp.com"),
    90: ("N", "gated-partner", "narrow", "none", "blocked", 0.7, "Private-capital market research.", "No self-serve public API", "Enterprise/contact-sales; no self-serve API", "https://pitchbook.com"),
    # --- AI, Research and Media-native ---
    91: ("N", "none", "none", "none", "blocked", 0.7, "AI research/notebook by Google.", "No public API (consumer product)", "No public API", "https://cloud.google.com/gemini"),
    92: ("OK", "gated-paid", "moderate", "official", "moderate", 0.6, "AI meeting notes / transcription.", "Limited API + MCP server", "Full API on business plans", "https://help.otter.ai"),
    93: ("K", "gated-paid", "moderate", "none", "moderate", 0.55, "AI meeting recorder/notetaker.", "REST, moderate (newer API)", "API on paid plans", "https://fathom.video"),
    94: ("O", "gated-partner", "narrow", "none", "hard", 0.45, "AI-powered research search engine.", "No public API yet (OAuth requested)", "No public API yet", "https://consensus.app"),
    95: ("K", "self-serve", "moderate", "none", "easy", 0.7, "Document parsing / ingestion API.", "REST, moderate", "", "https://reducto.ai"),
    96: ("K", "gated-paid", "moderate", "official", "moderate", 0.65, "Autonomous AI software engineer.", "REST + MCP, moderate", "API on paid/Teams plans", "https://docs.devin.ai"),
    97: ("K", "self-serve", "narrow", "none", "moderate", 0.5, "AI content/video generation suite.", "CLI/API, narrow", "", "https://higgsfield.ai"),
    98: ("N", "self-serve", "none", "none", "moderate", 0.75, "OSS CLI to render Mermaid diagrams.", "CLI/library, no hosted API", "CLI/library only — must wrap it", "https://github.com/mermaid-js/mermaid-cli"),
    99: ("K", "trial", "narrow", "none", "easy", 0.65, "Third-party YouTube transcript API.", "REST, narrow", "Unofficial third-party service", "https://www.transcriptapi.com"),
    100: ("OK", "gated-paid", "moderate", "none", "moderate", 0.6, "AI meeting recording / notes.", "REST, moderate", "API on paid plans", "https://grain.com"),
}

MCP_DETAIL = {
    2: "HubSpot MCP (official)", 12: "Intercom/Fin MCP", 55: "Apify MCP", 56: "Firecrawl MCP",
    57: "Bright Data MCP", 61: "GitHub MCP (official)", 62: "Vercel MCP", 64: "Cloudflare MCP",
    65: "Supabase MCP", 68: "MongoDB MCP", 70: "Sentry MCP", 71: "Notion MCP",
    73: "Linear MCP", 74: "Atlassian MCP", 81: "Stripe MCP", 92: "Otter MCP server",
    96: "Devin MCP",
}


def main() -> None:
    with open(ROOT / "data" / "apps.csv", encoding="utf-8") as f:
        apps = {int(r["id"]): r for r in csv.DictReader(f)}

    out = []
    for i in range(1, 101):
        a, access, breadth, mcp, build, conf, one, surface, blocker, ev = D[i]
        auth = [AUTH[c] for c in a]
        out.append({
            "id": i, "app": apps[i]["app"], "category": apps[i]["category"],
            "one_liner": one,
            "auth": auth,
            "auth_detail": " / ".join(auth),
            "access": access,
            "access_notes": blocker or ("Developer can self-serve credentials." if access in ("self-serve", "trial") else ""),
            "api_surface": surface,
            "api_breadth": breadth,
            "existing_mcp": mcp,
            "existing_mcp_detail": MCP_DETAIL.get(i, ""),
            "buildability": build,
            "main_blocker": blocker,
            "evidence_url": ev,
            "confidence": conf,
            "needs_review": conf < 0.6,
            "error": None,
            "_seed": True,
        })

    (ROOT / "results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(out)} seed records to results.json (marked _seed=true).")


if __name__ == "__main__":
    main()
