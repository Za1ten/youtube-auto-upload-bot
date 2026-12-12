<div align="center">

# YouTube Auto-Upload Bot

**Send a video to Telegram, get it on YouTube with an AI-written title, description and hashtags.**

![Python](https://img.shields.io/badge/Python_3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram_Bot-26A5E4?style=flat-square&logo=telegram&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white)
![YouTube](https://img.shields.io/badge/YouTube_Data_API_v3-FF0000?style=flat-square&logo=youtube&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

</div>

A Telegram bot that uses **Gemini AI** to analyze video content and automatically upload videos to YouTube with SEO-optimized metadata — all with a single message.

## Features

- **AI-Powered Analysis** — extracts frames from video and generates title, description, and hashtags using Google Gemini
- **SEO Optimization** — descriptions and tags are crafted to maximize reach on YouTube search
- **Smart Scheduling** — choose the optimal publish time based on US audience peak hours
- **Auto Fallback** — if one Gemini model hits its quota, the bot automatically tries the next available model
- **Fully Free** — runs on Gemini API free tier (up to 500 req/day) and YouTube Data API free quota (up to 6 uploads/day)
- **Edit Before Publishing** — review and edit title or description before upload

## Demo

```
You  →  [send video.mp4]
Bot  →  Analyzing video with Gemini AI...

Bot  →  AI Analysis Complete

        Title:
        "I Tried The Craziest Life Hacks For 24 Hours"

        Description:
        What happens when you spend an entire day testing viral life hacks?
        ...

        Hashtags:
        #lifehacks #viral #shorts #trending ...

        [ Publish Now          ]
        [ US Morning  8am EST  ]
        [ US Midday  12pm EST  ]
        [ US Evening  6pm EST  ]
        [ US Night   9pm EST   ]
        [ Edit Title ] [ Edit Description ]
        [ Cancel               ]

You  →  [tap US Evening 6pm EST]
Bot  →  Video Scheduled
        EST:    Mar 09 at 18:00
        Almaty: Mar 10 at 04:00
        https://youtube.com/watch?v=xxxx
```

## Tech Stack

| Tool | Purpose |
|------|---------|
| Python 3.11+ | Core language |
| python-telegram-bot | Telegram bot framework |
| Google Gemini API (`google-genai`) | AI video frame analysis |
| YouTube Data API v3 | Video upload & scheduling |
| OpenCV | Frame extraction from video |

## Project Structure

```
youtube-auto-upload-bot/
├── bot.py                  # Main bot logic
├── requirements.txt        # Python dependencies
├── client_secrets.json     # YouTube OAuth credentials (not committed)
├── .env.example            # Environment variables template
├── .gitignore
├── LICENSE
└── README.md
```

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/Za1ten/youtube-auto-upload-bot
cd youtube-auto-upload-bot
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Get API credentials

**Telegram Bot Token**
1. Open [@BotFather](https://t.me/BotFather) in Telegram
2. Send `/newbot` and follow the steps
3. Copy the token

**Gemini API Key**
1. Go to [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)
2. Click **Create API key** → **Create API key in new project**
3. Copy the key

**YouTube OAuth Credentials**
1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Enable **YouTube Data API v3**
3. Create **OAuth 2.0 Client ID** → Desktop app
4. Download JSON → rename to `client_secrets.json`
5. Add your Gmail to **OAuth consent screen → Test users**

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env`:
```
TELEGRAM_TOKEN=your_telegram_bot_token
GEMINI_API_KEY=your_gemini_api_key
```

### 5. Run the bot

```bash
python bot.py
```

On first run, a browser window will open — log in with your Google account and authorize YouTube access. The token is saved locally for future runs.

## Configuration

All settings are at the top of `bot.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `YOUTUBE_CATEGORY_ID` | `"23"` | Video category (23=Comedy, 24=Entertainment, 20=Gaming...) |
| `YOUTUBE_DEFAULT_PRIVACY` | `"public"` | Default privacy (public/private/unlisted) |
| `FRAMES_COUNT` | `6` | Frames extracted for AI analysis |
| `HASHTAGS_COUNT` | `10` | Number of hashtags to generate |
| `EXTRA_TAGS` | `["shorts", "viral", "trending"]` | Tags added to every upload |

## YouTube Category IDs

| ID | Category |
|----|---------|
| 10 | Music |
| 17 | Sports |
| 20 | Gaming |
| 22 | People & Blogs |
| 23 | Comedy |
| 24 | Entertainment |
| 26 | Howto & Style |
| 28 | Science & Technology |

## Free Tier Limits

| Service | Free Limit |
|---------|-----------|
| Gemini 3.1 Flash Lite | 500 requests/day |
| YouTube Data API | ~6 video uploads/day |

## License

[MIT](LICENSE): feel free to use and modify.
