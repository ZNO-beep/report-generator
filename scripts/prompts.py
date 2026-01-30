#!/usr/bin/env python3
"""
Smart default prompt generation for report specs.

Uses keyword-based heuristics to generate contextual starting-point prompts.
These are NOT LLM calls — they produce templates that clawdbot (Claude)
presents to the user and refines in conversation.

Stdlib only — runs on /usr/bin/python3 (Apple Python 3.9.6).
"""
from __future__ import annotations


# ---------------------------------------------------------------------------
# Domain keyword database
# ---------------------------------------------------------------------------

DOMAIN_KEYWORDS: dict[str, dict] = {
    "finance": {
        "triggers": [
            "market", "stock", "options", "trading", "finance", "invest",
            "spotgamma", "bloomberg", "wsj", "cnbc", "reuters", "earnings",
            "equity", "bond", "forex", "crypto", "portfolio", "hedge",
            "derivatives", "volatility", "gamma", "delta", "vix", "spx",
            "spy", "nasdaq", "dow", "s&p", "fed", "fomc", "treasury",
            "yield", "inflation", "gdp", "cpi", "ppi", "nonfarm",
            "wall street", "morning brew", "seeking alpha", "motley fool",
        ],
        "persona": "senior financial analyst",
        "focus": "key levels, sentiment, risk flags, and actionable insights",
        "synthesis_focus": (
            "Include: (1) Key Levels & Positioning, "
            "(2) Market Sentiment, (3) Notable Risks & Catalysts"
        ),
    },
    "tech": {
        "triggers": [
            "tech", "software", "github", "hacker news", "product hunt",
            "developer", "engineering", "ai", "machine learning", "startup",
            "saas", "cloud", "api", "framework", "programming", "code",
            "silicon valley", "techcrunch", "the verge", "ars technica",
            "wired", "deep learning", "llm", "openai", "anthropic",
        ],
        "persona": "technology analyst",
        "focus": "key trends, notable launches, technical implications, and industry impact",
        "synthesis_focus": (
            "Include: (1) Key Trends, "
            "(2) Notable Launches & Announcements, (3) Industry Implications"
        ),
    },
    "news": {
        "triggers": [
            "news", "headline", "breaking", "ap news", "associated press",
            "bbc", "cnn", "nyt", "new york times", "washington post",
            "guardian", "politico", "geopolitical", "world events",
        ],
        "persona": "news editor",
        "focus": "top stories, key facts, developing situations, and broader implications",
        "synthesis_focus": (
            "Include: (1) Top Stories, "
            "(2) Key Developments, (3) What to Watch"
        ),
    },
    "social": {
        "triggers": [
            "reddit", "twitter", "x.com", "social", "sentiment",
            "community", "forum", "discord", "telegram", "threads",
            "wallstreetbets", "wsb", "subreddit", "trending",
        ],
        "persona": "social media analyst",
        "focus": "dominant themes, sentiment shifts, notable discussions, and emerging narratives",
        "synthesis_focus": (
            "Include: (1) Dominant Themes, "
            "(2) Sentiment Overview, (3) Notable Discussions"
        ),
    },
    "research": {
        "triggers": [
            "research", "paper", "study", "academic", "journal",
            "arxiv", "pubmed", "science", "analysis", "data",
            "report", "whitepaper", "survey", "benchmark",
        ],
        "persona": "research analyst",
        "focus": "key findings, methodology highlights, practical implications, and limitations",
        "synthesis_focus": (
            "Include: (1) Key Findings, "
            "(2) Practical Implications, (3) Open Questions"
        ),
    },
    "competitor": {
        "triggers": [
            "competitor", "competitive", "rival", "benchmark",
            "market share", "pricing", "product comparison",
            "industry", "landscape", "swot",
        ],
        "persona": "competitive intelligence analyst",
        "focus": "strategic moves, product changes, pricing shifts, and market positioning",
        "synthesis_focus": (
            "Include: (1) Strategic Moves, "
            "(2) Product & Pricing Changes, (3) Competitive Positioning"
        ),
    },
}


# ---------------------------------------------------------------------------
# Domain detection
# ---------------------------------------------------------------------------

def _detect_domain(text: str, *extra_texts: str) -> str | None:
    """Detect the most likely domain from text using keyword matching.

    Returns the domain key (e.g., 'finance') or None if no match.
    """
    combined = " ".join([text] + list(extra_texts)).lower()
    scores: dict[str, int] = {}

    for domain, info in DOMAIN_KEYWORDS.items():
        score = sum(1 for trigger in info["triggers"] if trigger in combined)
        if score > 0:
            scores[domain] = score

    if not scores:
        return None

    return max(scores, key=scores.get)


# ---------------------------------------------------------------------------
# Prompt generation
# ---------------------------------------------------------------------------

def default_source_prompt(
    source_name: str,
    source_type: str = "",
    content_description: str = "",
    report_theme: str = "",
) -> str:
    """Generate a contextual default per-source prompt.

    Args:
        source_name: Name of the data source (e.g., "SpotGamma AM Note")
        source_type: Type of source (e.g., "scraper", "url", "command")
        content_description: What the source content contains
        report_theme: The report name/description for context

    Returns:
        A prompt string suitable as a per-source analysis prompt.
    """
    domain = _detect_domain(source_name, content_description, report_theme)

    if domain:
        info = DOMAIN_KEYWORDS[domain]
        prompt = (
            f"As a {info['persona']}, analyze the content from {source_name}. "
            f"Focus on {info['focus']}."
        )
    else:
        prompt = (
            f"Analyze the content from {source_name}. "
            f"Extract the key information, notable points, and actionable insights."
        )

    if content_description:
        prompt += f" The content contains: {content_description}."

    prompt += " Format key findings as bullet points."

    return prompt


def default_synthesis_prompt(
    report_name: str,
    report_description: str = "",
    source_names: list[str] | None = None,
) -> str:
    """Generate a contextual default synthesis prompt.

    Args:
        report_name: Name of the report (e.g., "AM Market Brief")
        report_description: Description of the report's purpose
        source_names: List of source names included in the report

    Returns:
        A prompt string for the final synthesis step.
    """
    domain = _detect_domain(report_name, report_description)
    sources_str = ", ".join(source_names) if source_names else "the provided sources"

    if domain:
        info = DOMAIN_KEYWORDS[domain]
        prompt = (
            f"You are a {info['persona']}. "
            f"Using the per-source analyses from {sources_str}, "
            f"produce a concise {report_name}. "
            f"{info['synthesis_focus']}. "
            f"Structure the report with clear section headers. "
            f"Keep it under 500 words."
        )
    else:
        prompt = (
            f"Synthesize the analyses from {sources_str} into a cohesive "
            f"{report_name}. Identify common themes, key findings, and notable "
            f"differences between sources. Structure with clear section headers. "
            f"Keep it under 500 words."
        )

    return prompt


def credential_instructions(env_prefix: str, auth_method: str) -> str:
    """Generate human-readable instructions for setting up credentials.

    Args:
        env_prefix: Environment variable prefix (e.g., "SPOTGAMMA")
        auth_method: Authentication method (e.g., "email_password", "google_oauth")

    Returns:
        Instruction text for the user.
    """
    if auth_method == "email_password":
        return (
            f"Add these credentials to ~/.clawdbot/.env:\n"
            f"  {env_prefix}_URL=<login URL>\n"
            f"  {env_prefix}_EMAIL=<your email>\n"
            f"  {env_prefix}_PASSWORD=<your password>\n"
            f"\n"
            f"Or provide the values now and I will save them securely."
        )
    elif auth_method in ("google_oauth", "browser_session"):
        return (
            f"This source uses browser-based authentication (e.g., Google OAuth).\n"
            f"No credentials are stored in .env. Instead:\n"
            f"  1. Run the scraper once with --headed to open a browser window\n"
            f"  2. Complete the login manually in the browser\n"
            f"  3. The session is saved automatically for future headless runs\n"
            f"  4. If the session expires, re-run with --headed"
        )
    elif auth_method == "api_key":
        return (
            f"Add the API key to ~/.clawdbot/.env:\n"
            f"  {env_prefix}_API_KEY=<your API key>\n"
            f"\n"
            f"Or provide the value now and I will save it securely."
        )
    else:
        return "No credentials required for this source."
