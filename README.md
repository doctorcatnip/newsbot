# AI News Telegram Bot

A Telegram bot powered by Claude AI that fetches and delivers the latest news on topics you care about.

## Features

- **On-demand news**: `/news` fetches the latest headlines for your topics right now
- **Scheduled delivery**: Automatically sends news digests at a configurable interval (default: every 6 hours)
- **Topic management**: Add, remove, and list your topics with simple commands
- **AI-powered search**: Uses Claude Opus with real-time web search to find relevant, recent news

## Setup

### 1. Get your API keys

- **Telegram Bot Token**: Message [@BotFather](https://t.me/botfather) on Telegram → `/newbot`
- **Anthropic API Key**: Get from [console.anthropic.com](https://console.anthropic.com)

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your tokens
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the bot

```bash
python bot.py
```

## Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Show welcome message and command list |
| `/topics` | Show your current tracked topics |
| `/addtopic <topic>` | Add a topic (e.g. `/addtopic AI`) |
| `/removetopic <topic>` | Remove a topic |
| `/news` | Fetch latest news for all your topics now |
| `/help` | Show help message |

## Configuration

Edit `.env` to customize:

```env
TELEGRAM_BOT_TOKEN=...
ANTHROPIC_API_KEY=...
NEWS_INTERVAL_HOURS=6   # How often to auto-deliver news (default: 6 hours)
```

## How It Works

1. When you request news (via `/news` or the scheduler), the bot calls Claude Opus with a web search tool
2. Claude searches the web for recent news on each of your topics
3. Claude summarizes the findings into a readable digest
4. The bot sends the digest to your Telegram chat

User data (topics) is stored locally in `user_data.json`.
