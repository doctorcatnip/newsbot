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
from linkedin_agent import (
    find_linkedin_contacts,
    format_profile_message,
    parse_search_params,
)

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
        "👋 *안녕하세요! AI 뉴스 & LinkedIn 컨택 봇입니다.*\n\n"
        "*📰 뉴스 명령어:*\n"
        "• /topics — 현재 관심 주제 보기\n"
        "• /addtopic `<주제>` — 주제 추가 (예: `/addtopic AI`)\n"
        "• /removetopic `<주제>` — 주제 제거\n"
        "• /news — 지금 바로 뉴스 가져오기\n\n"
        "*🔗 LinkedIn 명령어:*\n"
        "• /find `<검색조건>` — LinkedIn 컨택 찾기\n"
        "  예: `/find company:Google position:Engineer industry:AI`\n"
        "  또는: `/find 구글 소프트웨어엔지니어 AI`\n"
        "• /myprofile `<내 소개>` — DM용 내 프로필 설정\n"
        "• /myprofile show — 내 프로필 확인\n\n"
        "• /help — 이 메시지 보기\n\n"
        f"📅 뉴스는 {NEWS_INTERVAL_HOURS:.0f}시간마다 자동 발송됩니다.",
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


async def myprofile_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text(
            "사용법:\n"
            "• `/myprofile <내 소개>` — 프로필 설정\n"
            "• `/myprofile show` — 현재 프로필 보기\n\n"
            "예시:\n"
            "`/myprofile B2B SaaS 스타트업 창업자. AI 기반 영업 자동화 툴을 개발 중. "
            "투자자 및 파트너십 기회 탐색 중.`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if context.args[0].lower() == "show":
        profile = storage.get_user_profile(chat_id)
        if profile:
            await update.message.reply_text(
                f"📋 *내 LinkedIn 프로필:*\n{profile}",
                parse_mode=ParseMode.MARKDOWN,
            )
        else:
            await update.message.reply_text(
                "아직 프로필이 설정되지 않았습니다.\n"
                "`/myprofile <내 소개>` 로 설정해주세요.",
                parse_mode=ParseMode.MARKDOWN,
            )
        return

    profile_text = " ".join(context.args)
    storage.set_user_profile(chat_id, profile_text)
    await update.message.reply_text(
        "✅ *프로필이 저장되었습니다!*\n\n"
        f"_{profile_text}_\n\n"
        "이제 `/find` 로 LinkedIn 컨택을 찾으면 이 프로필 기반으로 맞춤 DM이 작성됩니다.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def find_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text(
            "🔍 *LinkedIn 컨택 찾기*\n\n"
            "사용법:\n"
            "`/find company:<회사> position:<포지션> industry:<업계> keywords:<키워드>`\n\n"
            "또는 자유 형식:\n"
            "`/find 구글 소프트웨어엔지니어 AI 스타트업`\n\n"
            "예시:\n"
            "• `/find company:Google position:Engineer industry:AI`\n"
            "• `/find company:카카오 position:PM keywords:핀테크`\n"
            "• `/find VC 투자자 시리즈A 스타트업`\n\n"
            "💡 팁: `/myprofile` 로 내 소개를 먼저 설정하면 맞춤 DM이 작성됩니다.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    query = " ".join(context.args)
    params = parse_search_params(query)
    user_profile = storage.get_user_profile(chat_id)

    search_desc = params.to_search_description()
    await update.message.reply_text(
        f"🔍 LinkedIn 검색 중...\n*{search_desc}*\n\n잠시만 기다려주세요.",
        parse_mode=ParseMode.MARKDOWN,
    )

    try:
        profiles = await find_linkedin_contacts(params, user_profile, anthropic_client)
    except Exception as e:
        logger.error("LinkedIn search error for chat %d: %s", chat_id, e)
        await update.message.reply_text(
            "검색 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요."
        )
        return

    if not profiles:
        await update.message.reply_text(
            "😔 검색 조건에 맞는 LinkedIn 프로필을 찾지 못했습니다.\n\n"
            "다른 키워드로 다시 시도해보세요:\n"
            "• 회사명이나 포지션을 영문으로도 시도해보세요\n"
            "• 더 일반적인 키워드를 사용해보세요"
        )
        return

    header = f"✅ *{len(profiles)}명의 LinkedIn 컨택을 찾았습니다!*\n"
    if not user_profile:
        header += "\n💡 `/myprofile <내 소개>` 로 프로필을 설정하면 맞춤 DM 메시지가 함께 제공됩니다.\n"
    header += "\n" + "─" * 30

    await update.message.reply_text(header, parse_mode=ParseMode.MARKDOWN)

    for i, profile in enumerate(profiles, 1):
        msg = format_profile_message(profile, i)
        await _send_long_message(chat_id, msg, context.bot)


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
    app.add_handler(CommandHandler("find", find_command))
    app.add_handler(CommandHandler("myprofile", myprofile_command))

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
