"""
News fetching agent using Claude with web search.
"""

import anthropic
import logging

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a news reporter AI. Your job is to find the latest and most relevant
news for given topics. When searching for news:
1. Search for recent articles (last 24-48 hours when possible)
2. Summarize each news item concisely (2-3 sentences max)
3. Include the source name when available
4. Focus on factual, important developments
5. Format your response as a structured news digest

Present the news in this format for each topic:
📰 **[TOPIC NAME]**
• [News headline]: [Brief summary] (Source: [source name])
• [News headline]: [Brief summary] (Source: [source name])
...

If no recent news is found for a topic, say so clearly.
Keep the total response concise and readable in a Telegram message."""


async def fetch_news_for_topics(topics: list[str], client: anthropic.AsyncAnthropic) -> str:
    """
    Use Claude with web search to find news for the given topics.
    Returns a formatted string ready to send via Telegram.
    """
    if not topics:
        return "No topics configured. Use /addtopic to add topics you want news about."

    topics_str = ", ".join(topics)
    prompt = f"""Please search for the latest news on these topics: {topics_str}

For each topic, find 2-3 of the most important and recent news items from the last 24-48 hours.
Search each topic separately to ensure good coverage."""

    try:
        messages = [{"role": "user", "content": prompt}]

        # Use Claude with web search for real-time news
        # Run the agentic loop until Claude is done searching
        while True:
            response = await client.messages.create(
                model="claude-opus-4-6",
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                tools=[{"type": "web_search_20260209", "name": "web_search"}],
                messages=messages,
            )

            # Collect text from this response
            text_content = []
            for block in response.content:
                if block.type == "text":
                    text_content.append(block.text)

            # If Claude is done (no more tool calls), return the final response
            if response.stop_reason == "end_turn":
                final_text = "\n".join(text_content)
                if final_text.strip():
                    return final_text
                return "No news found for your topics at this time. Try again later."

            # If server-side tools hit iteration limit, re-send to continue
            if response.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": response.content})
                continue

            # Claude wants to use more tools — append response and continue the loop
            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})
                # Web search is server-side; no client-side execution needed
                # Just continue the loop so Claude can process the results
                continue

            # Unexpected stop reason
            break

        return "Unable to fetch news at this time. Please try again later."

    except anthropic.APIError as e:
        logger.error("Anthropic API error: %s", e)
        return f"Error fetching news: {e.message}"
    except Exception as e:
        logger.error("Unexpected error fetching news: %s", e)
        return "An unexpected error occurred while fetching news."
