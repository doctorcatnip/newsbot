"""
LinkedIn contact finder agent using Claude with web search.
Searches for relevant LinkedIn profiles and generates personalized DM messages.
"""

import anthropic
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

SEARCH_SYSTEM_PROMPT = """You are a LinkedIn contact research specialist. Your job is to find real LinkedIn profiles matching given search criteria.

When searching for LinkedIn profiles:
1. Use web_search to search for LinkedIn profiles with queries like:
   site:linkedin.com/in/ "[company]" "[position]" "[industry]"
2. Try multiple search queries to find 3-5 relevant profiles
3. For each profile found, extract:
   - Full name
   - Current title/position
   - Current company
   - LinkedIn profile URL (must start with linkedin.com/in/)
   - Brief description of their background (from search snippet)
4. Only include profiles where you found an actual LinkedIn URL
5. Format your final response as a JSON array like this:

```json
[
  {
    "name": "Jane Doe",
    "title": "Software Engineer",
    "company": "Google",
    "linkedin_url": "https://www.linkedin.com/in/janedoe",
    "background": "5+ years at Google, previously at Meta, focuses on ML infrastructure"
  }
]
```

If you cannot find any matching profiles, return an empty array: []
Return ONLY the JSON, no other text."""

DM_SYSTEM_PROMPT = """You are an expert at writing personalized, warm LinkedIn connection request messages and DMs.

Write messages that:
1. Are concise (under 300 characters for connection requests, under 500 for DMs)
2. Reference something specific about the person's background
3. Clearly state who you are and why you're reaching out
4. End with a specific, low-commitment call to action
5. Sound human and genuine, not salesy or generic
6. Are written in Korean if the sender's profile is in Korean, otherwise English

Format your response as:
---CONNECTION REQUEST---
[connection request message - max 300 chars]

---DM MESSAGE---
[follow-up DM message - max 500 chars]"""


@dataclass
class LinkedInProfile:
    name: str
    title: str
    company: str
    linkedin_url: str
    background: str
    connection_request: str = ""
    dm_message: str = ""


@dataclass
class SearchParams:
    company: Optional[str] = None
    position: Optional[str] = None
    industry: Optional[str] = None
    keywords: list[str] = field(default_factory=list)

    def to_search_description(self) -> str:
        parts = []
        if self.company:
            parts.append(f"회사: {self.company}")
        if self.position:
            parts.append(f"포지션: {self.position}")
        if self.industry:
            parts.append(f"업계: {self.industry}")
        if self.keywords:
            parts.append(f"키워드: {', '.join(self.keywords)}")
        return " | ".join(parts) if parts else "일반 검색"


def parse_search_params(text: str) -> SearchParams:
    """
    Parse search parameters from command text.
    Supports two formats:
    1. Key-value: company:Google position:"Software Engineer" industry:AI keywords:startup,ML
    2. Free-form: Google Software Engineer AI startup
    """
    params = SearchParams()
    remaining = text.strip()

    # Try key:value parsing
    company_match = re.search(r'company[:\s]+"?([^"]+?)"?(?:\s+\w+:|$)', remaining, re.I)
    if not company_match:
        company_match = re.search(r'company[:\s]+([^\s"]+)', remaining, re.I)
    if company_match:
        params.company = company_match.group(1).strip()

    position_match = re.search(r'position[:\s]+"([^"]+)"', remaining, re.I)
    if not position_match:
        position_match = re.search(r'position[:\s]+([^\s"]+(?:\s+[^\s"]+)*?)(?:\s+\w+:|$)', remaining, re.I)
    if position_match:
        params.position = position_match.group(1).strip()

    industry_match = re.search(r'industry[:\s]+"?([^"]+?)"?(?:\s+\w+:|$)', remaining, re.I)
    if not industry_match:
        industry_match = re.search(r'industry[:\s]+([^\s"]+)', remaining, re.I)
    if industry_match:
        params.industry = industry_match.group(1).strip()

    keywords_match = re.search(r'keywords?[:\s]+([^\s]+(?:,[^\s]+)*)', remaining, re.I)
    if keywords_match:
        params.keywords = [k.strip() for k in keywords_match.group(1).split(",")]

    # If no structured params found, treat the whole text as free-form keywords
    has_any = any([params.company, params.position, params.industry, params.keywords])
    if not has_any and remaining:
        params.keywords = remaining.split()

    return params


async def _run_agentic_loop(client: anthropic.AsyncAnthropic, system: str, prompt: str) -> str:
    """Run a Claude agentic loop with web search, return final text."""
    messages = [{"role": "user", "content": prompt}]

    for _ in range(10):  # max iterations
        response = await client.messages.create(
            model="claude-opus-4-6",
            max_tokens=2048,
            system=system,
            tools=[{"type": "web_search_20260209", "name": "web_search"}],
            messages=messages,
        )

        text_blocks = [b.text for b in response.content if b.type == "text"]

        if response.stop_reason in ("end_turn",):
            return "\n".join(text_blocks)

        if response.stop_reason in ("pause_turn", "tool_use"):
            messages.append({"role": "assistant", "content": response.content})
            continue

        break

    return "\n".join(text_blocks) if text_blocks else ""


def _extract_json_profiles(text: str) -> list[dict]:
    """Extract JSON array from Claude's response."""
    import json

    # Try to find JSON block in the response
    json_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass

    # Try bare JSON array
    array_match = re.search(r'\[.*\]', text, re.DOTALL)
    if array_match:
        try:
            return json.loads(array_match.group(0))
        except json.JSONDecodeError:
            pass

    return []


def _parse_dm_messages(text: str) -> tuple[str, str]:
    """Parse connection request and DM message from Claude's response."""
    connection = ""
    dm = ""

    conn_match = re.search(r'---CONNECTION REQUEST---\s*(.*?)(?:---DM MESSAGE---|$)', text, re.DOTALL)
    if conn_match:
        connection = conn_match.group(1).strip()

    dm_match = re.search(r'---DM MESSAGE---\s*(.*?)(?:---|$)', text, re.DOTALL)
    if dm_match:
        dm = dm_match.group(1).strip()

    return connection, dm


async def find_linkedin_contacts(
    params: SearchParams,
    user_profile: str,
    client: anthropic.AsyncAnthropic,
) -> list[LinkedInProfile]:
    """
    Main entry point: search LinkedIn for contacts matching params,
    then generate personalized DM messages for each.
    Returns a list of LinkedInProfile objects.
    """
    # Build the search prompt
    criteria_parts = []
    if params.company:
        criteria_parts.append(f"- Company: {params.company}")
    if params.position:
        criteria_parts.append(f"- Position/Role: {params.position}")
    if params.industry:
        criteria_parts.append(f"- Industry: {params.industry}")
    if params.keywords:
        criteria_parts.append(f"- Additional keywords: {', '.join(params.keywords)}")

    criteria_str = "\n".join(criteria_parts) if criteria_parts else f"- Keywords: {' '.join(params.keywords)}"

    search_prompt = f"""Find LinkedIn profiles of people matching these criteria:
{criteria_str}

Search LinkedIn using web_search with queries like:
- site:linkedin.com/in/ {params.company or ''} {params.position or ''} {params.industry or ''}
- Try variations to find 3-5 real profiles with valid LinkedIn URLs

Return the results as a JSON array."""

    logger.info("Searching LinkedIn for: %s", params.to_search_description())

    try:
        raw_result = await _run_agentic_loop(client, SEARCH_SYSTEM_PROMPT, search_prompt)
        profiles_data = _extract_json_profiles(raw_result)

        if not profiles_data:
            logger.warning("No profiles found in response: %s", raw_result[:200])
            return []

        profiles = []
        for p in profiles_data[:5]:  # limit to 5 profiles
            try:
                profile = LinkedInProfile(
                    name=p.get("name", "Unknown"),
                    title=p.get("title", ""),
                    company=p.get("company", ""),
                    linkedin_url=p.get("linkedin_url", ""),
                    background=p.get("background", ""),
                )
                if not profile.linkedin_url:
                    continue
                profiles.append(profile)
            except (KeyError, TypeError) as e:
                logger.warning("Skipping malformed profile entry: %s", e)
                continue

        # Generate DM messages for each profile
        if user_profile:
            for profile in profiles:
                dm_prompt = f"""Write a LinkedIn connection request and DM for reaching out to this person:

Target person:
- Name: {profile.name}
- Title: {profile.title}
- Company: {profile.company}
- Background: {profile.background}

My profile / reason for reaching out:
{user_profile}

Write a genuine, personalized connection request (max 300 chars) and follow-up DM (max 500 chars)."""

                try:
                    dm_response = await client.messages.create(
                        model="claude-opus-4-6",
                        max_tokens=1024,
                        system=DM_SYSTEM_PROMPT,
                        messages=[{"role": "user", "content": dm_prompt}],
                    )
                    dm_text = dm_response.content[0].text if dm_response.content else ""
                    profile.connection_request, profile.dm_message = _parse_dm_messages(dm_text)
                except anthropic.APIError as e:
                    logger.error("Error generating DM for %s: %s", profile.name, e)

        return profiles

    except anthropic.APIError as e:
        logger.error("Anthropic API error during LinkedIn search: %s", e)
        raise
    except Exception as e:
        logger.error("Unexpected error during LinkedIn search: %s", e)
        raise


def format_profile_message(profile: LinkedInProfile, index: int) -> str:
    """Format a single LinkedIn profile result for Telegram."""
    lines = [
        f"👤 *{index}. {profile.name}*",
        f"💼 {profile.title}",
        f"🏢 {profile.company}",
    ]

    if profile.background:
        lines.append(f"📝 {profile.background}")

    if profile.linkedin_url:
        lines.append(f"🔗 [LinkedIn 프로필]({profile.linkedin_url})")

    if profile.connection_request:
        lines.append(f"\n*연결 요청 메시지:*\n```\n{profile.connection_request}\n```")

    if profile.dm_message:
        lines.append(f"\n*DM 메시지:*\n```\n{profile.dm_message}\n```")

    return "\n".join(lines)
