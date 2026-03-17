# AI News & LinkedIn Contact Finder Bot

A Telegram bot powered by Claude AI that:
- Fetches and delivers the latest news on topics you care about
- Finds relevant LinkedIn contacts and generates personalized DM messages

## Features

### 📰 News
- **On-demand news**: `/news` fetches the latest headlines for your topics right now
- **Scheduled delivery**: Automatically sends news digests at a configurable interval (default: every 6 hours)
- **Topic management**: Add, remove, and list your topics with simple commands
- **AI-powered search**: Uses Claude Opus with real-time web search

### 🔗 LinkedIn Contact Finder
- **Smart search**: Find people on LinkedIn by company, position, industry, and keywords
- **Profile results**: Get real LinkedIn profile URLs with background info
- **Personalized DMs**: Auto-generates tailored connection requests and DM messages based on your profile
- **Flexible search syntax**: Key-value format or free-form text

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
| `/help` | Show help message |
| **News** | |
| `/topics` | Show your current tracked topics |
| `/addtopic <topic>` | Add a topic (e.g. `/addtopic AI`) |
| `/removetopic <topic>` | Remove a topic |
| `/news` | Fetch latest news for all your topics now |
| **LinkedIn** | |
| `/find <criteria>` | Find LinkedIn contacts (see examples below) |
| `/myprofile <bio>` | Set your profile for personalized DMs |
| `/myprofile show` | Show your current profile |

### `/find` Examples

```
# Key-value format
/find company:Google position:Engineer industry:AI
/find company:카카오 position:PM keywords:핀테크,B2B

# Free-form
/find VC 투자자 시리즈A 스타트업
/find Google Software Engineer machine learning
```

### Workflow

1. Set your profile: `/myprofile B2B SaaS 스타트업 창업자. AI 기반 영업 자동화 툴 개발 중. 파트너십 및 투자자 탐색 중.`
2. Find contacts: `/find company:OpenAI industry:AI position:BD`
3. Receive: LinkedIn profile URLs + personalized connection request + DM message for each person

## Configuration

Edit `.env` to customize:

```env
TELEGRAM_BOT_TOKEN=...
ANTHROPIC_API_KEY=...
NEWS_INTERVAL_HOURS=6   # How often to auto-deliver news (default: 6 hours)
```

## Deployment

### Render.com

1. Push this repo to GitHub
2. Create a new **Web Service** on [render.com](https://render.com)
3. Set **Start Command**: `python bot.py`
4. Add environment variables: `TELEGRAM_BOT_TOKEN`, `ANTHROPIC_API_KEY`
5. Use a persistent disk (at `/data`) for `user_data.json` — update `STORAGE_FILE` in `storage.py` to `/data/user_data.json`

### Replit

1. Import the repo into [replit.com](https://replit.com)
2. Add Secrets: `TELEGRAM_BOT_TOKEN`, `ANTHROPIC_API_KEY`
3. Set Run command: `python bot.py`
4. Enable **Always On** to keep the bot running

## How It Works

### News
1. The bot calls Claude Opus with a web search tool
2. Claude searches the web for recent news on each topic
3. Claude summarizes findings into a readable digest
4. The bot sends the digest to your Telegram chat

### LinkedIn Contact Finder
1. Claude uses web search with `site:linkedin.com/in/` queries to find real profiles
2. Extracts names, titles, companies, and profile URLs
3. For each profile, generates a personalized connection request and DM based on your saved profile
4. Results are sent directly to your Telegram chat

User data (topics, profile) is stored locally in `user_data.json`.
