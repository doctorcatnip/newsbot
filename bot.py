"""
Telegram News Bot powered by Claude AI.
Fetches and delivers news on user-configured topics.
"""

import logging
import os

import anthropic
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

import storage
from news_agent import fetch_news_for_topics

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
NEWS_INTERVAL_HOURS = float(os.getenv("NEWS_INTERVAL_HOURS", "6"))

anthropic_client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)


# ── Command handlers ──────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 *Welcome to the AI News Bot!*\n\n"
        "I use Claude AI to fetch the latest news on topics you care about.\n\n"
        "*Commands:*\n"
        "• /topics — Show your current topics\n"
        "• /addtopic `<topic>` — Add a topic (e.g. `/addtopic AI`)\n"
        "• /removetopic `<topic>` — Remove a topic\n"
        "• /news — Fetch news right now\n"
        "• /help — Show this message\n\n"
        f"📅 News is also delivered automatically every {NEWS_INTERVAL_HOURS:.0f} hours.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)


async def topics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    topics = storage.get_topics(chat_id)
    if not topics:
        await update.message.reply_text(
            "You have no topics yet. Add one with:\n`/addtopic Bitcoin`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    topics_list = "\n".join(f"  • {t}" for t in topics)
    await update.message.reply_text(
        f"📋 *Your topics:*\n{topics_list}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def addtopic_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text(
            "Usage: `/addtopic <topic>`\nExample: `/addtopic Climate Change`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    topic = " ".join(context.args)
    if len(topic) > 100:
        await update.message.reply_text("Topic name is too long (max 100 characters).")
        return
    added = storage.add_topic(chat_id, topic)
    if added:
        await update.message.reply_text(f"✅ Added topic: *{topic}*", parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(f"Topic *{topic}* is already in your list.", parse_mode=ParseMode.MARKDOWN)


async def removetopic_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text(
            "Usage: `/removetopic <topic>`\nExample: `/removetopic Bitcoin`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    topic = " ".join(context.args)
    removed = storage.remove_topic(chat_id, topic)
    if removed:
        await update.message.reply_text(f"🗑️ Removed topic: *{topic}*", parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(
            f"Topic *{topic}* was not found in your list.\n"
            "Use /topics to see your current topics.",
            parse_mode=ParseMode.MARKDOWN,
        )


async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    topics = storage.get_topics(chat_id)
    if not topics:
        await update.message.reply_text(
            "You have no topics configured. Add some with:\n`/addtopic AI`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await update.message.reply_text("🔍 Fetching latest news, please wait...")
    news = await fetch_news_for_topics(topics, anthropic_client)
    await _send_long_message(update.effective_chat.id, news, context.bot)


# ── Scheduled news delivery ───────────────────────────────────────────────────

async def send_scheduled_news(application: Application) -> None:
    """Called by the scheduler to push news to all users with topics."""
    chat_ids = storage.get_all_chat_ids()
    logger.info("Scheduled news: delivering to %d chats", len(chat_ids))
    for chat_id in chat_ids:
        topics = storage.get_topics(chat_id)
        if not topics:
            continue
        try:
            news = await fetch_news_for_topics(topics, anthropic_client)
            await _send_long_message(chat_id, f"📬 *Your scheduled news digest:*\n\n{news}", application.bot)
        except Exception as e:
            logger.error("Error sending scheduled news to %d: %s", chat_id, e)


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _send_long_message(chat_id: int, text: str, bot) -> None:
    """Send a message, splitting it if it exceeds Telegram's 4096-char limit."""
    max_len = 4096
    if len(text) <= max_len:
        await bot.send_message(chat_id, text, parse_mode=ParseMode.MARKDOWN)
        return
    # Split on double newlines to keep sections intact
    chunks = []
    current = ""
    for paragraph in text.split("\n\n"):
        if len(current) + len(paragraph) + 2 > max_len:
            if current:
                chunks.append(current.strip())
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current.strip())
    for chunk in chunks:
        await bot.send_message(chat_id, chunk, parse_mode=ParseMode.MARKDOWN)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and fill in your tokens.")
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill in your tokens.")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("topics", topics_command))
    app.add_handler(CommandHandler("addtopic", addtopic_command))
    app.add_handler(CommandHandler("removetopic", removetopic_command))
    app.add_handler(CommandHandler("news", news_command))

    # Schedule periodic news delivery
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        send_scheduled_news,
        trigger="interval",
        hours=NEWS_INTERVAL_HOURS,
        kwargs={"application": app},
        id="scheduled_news",
    )
    scheduler.start()
    logger.info("Scheduled news every %.0f hour(s)", NEWS_INTERVAL_HOURS)

    logger.info("Bot started. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
