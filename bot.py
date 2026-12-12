"""
YouTube Auto-Upload Bot
Telegram bot that analyzes video content using Gemini AI and automatically
uploads videos to YouTube with SEO-optimized titles, descriptions, and hashtags.

Author: Nurdaulet Kulmaganbetov
GitHub: github.com/Za1ten/youtube-auto-upload-bot
"""

import os
import sys
import logging
import tempfile
import asyncio
import base64
from pathlib import Path
from datetime import datetime, timedelta, timezone

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
import google.genai as genai
from google.genai import types
import cv2
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import pickle
import json
import re
from dotenv import load_dotenv
load_dotenv()

# ──────────────────────────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────────────────────────

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY   = os.getenv("GEMINI_API_KEY",  "YOUR_GEMINI_API_KEY")
ALLOWED_USER_IDS = []  # Leave empty to allow all users

# YouTube settings
YOUTUBE_SCOPES      = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRETS_FILE = "client_secrets.json"
TOKEN_PICKLE_FILE   = "youtube_token.pickle"

# Video metadata defaults
YOUTUBE_CATEGORY_ID = "23"   # 23=Comedy | 24=Entertainment | 22=People&Blogs
#                              # 20=Gaming | 28=Science&Tech  | 17=Sports | 10=Music
YOUTUBE_DEFAULT_PRIVACY = "public"   # public | private | unlisted
FRAMES_COUNT    = 6      # Number of frames to extract for AI analysis
HASHTAGS_COUNT  = 10     # Number of hashtags to generate
EXTRA_TAGS      = ["shorts", "viral", "trending"]  # Tags added to every video

# Gemini models — tried in order, falls back to next if quota exceeded
GEMINI_MODELS = [
    "gemini-3.1-flash-lite",  # 500 req/day free
    "gemini-3-flash",         # 20 req/day free
    "gemini-2.5-flash-lite",  # 20 req/day free
    "gemini-2.5-flash",       # 20 req/day free
]

# Optimal publish times for US audience (stored as UTC hours)
SCHEDULE_SLOTS = {
    "now":       {"label": "Publish Now",          "utc_hour": None},
    "us_morning":{"label": "US Morning  (8am EST)", "utc_hour": 13},
    "us_midday": {"label": "US Midday  (12pm EST)", "utc_hour": 17},
    "us_evening":{"label": "US Evening  (6pm EST)", "utc_hour": 23},
    "us_night":  {"label": "US Night   (9pm EST)",  "utc_hour": 2},
}

# ──────────────────────────────────────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
    stream=sys.stdout
)
logger = logging.getLogger(__name__)

# In-memory session store
user_sessions: dict = {}

# ──────────────────────────────────────────────────────────────────────────────
# AI Prompt
# ──────────────────────────────────────────────────────────────────────────────

AI_PROMPT = f"""You are a professional YouTube SEO specialist targeting a global English-speaking audience.
I am sending you {FRAMES_COUNT} frames extracted from a short video.

Analyze the frames and return ONLY valid JSON (no markdown, no extra text):
{{
  "title": "Catchy, search-optimized English title under 70 characters",
  "description": "2-3 engaging sentences to hook the viewer.\\n\\nKey highlights of the video.\\n\\n👍 Like & Subscribe for more!",
  "hashtags": {json.dumps([f"tag{i}" for i in range(1, HASHTAGS_COUNT + 1)])},
  "tags": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5", "keyword6", "keyword7"]
}}

Requirements:
- Language: English only
- Title: emotional, curiosity-driven, include main keyword
- Description: friendly tone, use emojis for structure
- Hashtags: trending English hashtags WITHOUT the # symbol
- Tags: high-search-volume keywords optimized for YouTube algorithm"""

# ──────────────────────────────────────────────────────────────────────────────
# Video Analysis (Gemini AI)
# ──────────────────────────────────────────────────────────────────────────────

def extract_frames(video_path: str) -> list[bytes]:
    """Extract evenly-spaced frames from a video file."""
    cap = cv2.VideoCapture(video_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_indices = [int(total_frames * i / FRAMES_COUNT) for i in range(FRAMES_COUNT)]

    frames = []
    for idx in frame_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        success, frame = cap.read()
        if success:
            _, buffer = cv2.imencode(".jpg", frame)
            frames.append(buffer.tobytes())

    cap.release()
    logger.info(f"Extracted {len(frames)} frames from video")
    return frames


def analyze_video(video_path: str) -> dict:
    """
    Send video frames to Gemini AI and get SEO metadata.
    Automatically falls back to the next available model if quota is exceeded.
    """
    client = genai.Client(api_key=GEMINI_API_KEY)
    frames = extract_frames(video_path)

    if not frames:
        raise ValueError("Failed to extract frames from video")

    # Build content: frames + prompt
    contents = [
        types.Part.from_bytes(data=frame, mime_type="image/jpeg")
        for frame in frames
    ]
    contents.append(AI_PROMPT)

    last_error = None
    for model in GEMINI_MODELS:
        try:
            logger.info(f"Requesting analysis from model: {model}")
            response = client.models.generate_content(model=model, contents=contents)

            # Clean response and parse JSON
            text = re.sub(r"```(?:json)?\s*", "", response.text.strip())
            text = re.sub(r"```\s*$", "", text).strip()
            result = json.loads(text)

            logger.info(f"Analysis complete using model: {model}")
            return result

        except Exception as e:
            logger.warning(f"Model {model} failed: {e}")
            last_error = e

    raise RuntimeError(f"All Gemini models exhausted. Last error: {last_error}")

# ──────────────────────────────────────────────────────────────────────────────
# YouTube Upload
# ──────────────────────────────────────────────────────────────────────────────

def get_youtube_client():
    """Authenticate and return a YouTube API client."""
    credentials = None

    if os.path.exists(TOKEN_PICKLE_FILE):
        with open(TOKEN_PICKLE_FILE, "rb") as f:
            credentials = pickle.load(f)

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                CLIENT_SECRETS_FILE, YOUTUBE_SCOPES
            )
            credentials = flow.run_local_server(port=8080)

        with open(TOKEN_PICKLE_FILE, "wb") as f:
            pickle.dump(credentials, f)

    return build("youtube", "v3", credentials=credentials)


def compute_publish_time(slot_key: str) -> str | None:
    """
    Compute the next UTC datetime for a given schedule slot.
    Returns ISO 8601 string or None for immediate publishing.
    """
    slot = SCHEDULE_SLOTS.get(slot_key, {})
    target_hour = slot.get("utc_hour")

    if target_hour is None:
        return None

    now = datetime.now(timezone.utc)
    target = now.replace(hour=target_hour, minute=0, second=0, microsecond=0)

    if target <= now:
        target += timedelta(days=1)

    return target.strftime("%Y-%m-%dT%H:%M:%SZ")


def upload_video(video_path: str, title: str, description: str,
                 tags: list, hashtags: list, publish_at: str = None) -> tuple[str, str | None]:
    """
    Upload a video to YouTube with the given metadata.
    If publish_at is set, the video is scheduled (uploaded as private).
    Returns (video_url, scheduled_time).
    """
    youtube = get_youtube_client()

    # Append hashtags to description
    hashtag_line = " ".join(f"#{tag}" for tag in hashtags)
    full_description = f"{description}\n\n{hashtag_line}"

    status = {
        "privacyStatus": "private" if publish_at else YOUTUBE_DEFAULT_PRIVACY,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": title,
            "description": full_description,
            "tags": list(set(tags + hashtags + EXTRA_TAGS)),
            "categoryId": YOUTUBE_CATEGORY_ID,
        },
        "status": status,
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    upload_request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media
    )

    response = None
    while response is None:
        status_update, response = upload_request.next_chunk()
        if status_update:
            progress = int(status_update.progress() * 100)
            logger.info(f"Upload progress: {progress}%")

    video_url = f"https://www.youtube.com/watch?v={response['id']}"
    logger.info(f"Upload complete: {video_url}")
    return video_url, publish_at

# ──────────────────────────────────────────────────────────────────────────────
# Telegram Handlers
# ──────────────────────────────────────────────────────────────────────────────

def is_authorized(user_id: int) -> bool:
    return not ALLOWED_USER_IDS or user_id in ALLOWED_USER_IDS


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "YouTube Auto-Upload Bot\n\n"
        "Send me a video and I will:\n"
        "1. Extract key frames\n"
        "2. Generate SEO-optimized title, description & hashtags using Gemini AI\n"
        "3. Let you choose the best publish time for US audience\n"
        "4. Upload to your YouTube channel automatically\n\n"
        "Supported formats: MP4, MOV, AVI (max 50 MB via Telegram)"
    )


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if not is_authorized(user_id):
        await update.message.reply_text("Unauthorized.")
        return

    video = update.message.video or update.message.document
    if not video:
        await update.message.reply_text("Please send a video file.")
        return

    status = await update.message.reply_text("Downloading video...")

    try:
        tg_file = await context.bot.get_file(video.file_id)
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            tmp_path = tmp.name

        await tg_file.download_to_drive(tmp_path)
        await status.edit_text("Analyzing video with Gemini AI...")

        loop = asyncio.get_event_loop()
        metadata = await loop.run_in_executor(None, analyze_video, tmp_path)

        user_sessions[user_id] = {
            "video_path": tmp_path,
            "title":      metadata.get("title", "Untitled"),
            "description":metadata.get("description", ""),
            "hashtags":   metadata.get("hashtags", []),
            "tags":       metadata.get("tags", []),
        }

        await render_preview(update, user_id, status)

    except Exception as e:
        logger.exception(e)
        await status.edit_text(f"Error: {e}")


async def render_preview(update, user_id: int, message=None):
    """Render the AI-generated metadata preview with action buttons."""
    session = user_sessions.get(user_id, {})
    hashtag_str = " ".join(f"#{h}" for h in session.get("hashtags", []))

    text = (
        f"*AI Analysis Complete*\n\n"
        f"*Title:*\n`{session['title']}`\n\n"
        f"*Description:*\n{session['description'][:350]}...\n\n"
        f"*Hashtags:*\n{hashtag_str}"
    )

    keyboard = [
        [InlineKeyboardButton("Publish Now",           callback_data="sched_now")],
        [InlineKeyboardButton("US Morning  (8am EST)", callback_data="sched_us_morning")],
        [InlineKeyboardButton("US Midday  (12pm EST)", callback_data="sched_us_midday")],
        [InlineKeyboardButton("US Evening  (6pm EST)", callback_data="sched_us_evening")],
        [InlineKeyboardButton("US Night   (9pm EST)",  callback_data="sched_us_night")],
        [
            InlineKeyboardButton("Edit Title", callback_data="edit_title"),
            InlineKeyboardButton("Edit Description", callback_data="edit_desc"),
        ],
        [InlineKeyboardButton("Cancel", callback_data="cancel")],
    ]

    markup = InlineKeyboardMarkup(keyboard)
    if message:
        await message.edit_text(text, parse_mode="Markdown", reply_markup=markup)
    else:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=markup)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    await query.answer()

    # ── Schedule / publish ──────────────────────────────────────────────────
    if query.data.startswith("sched_"):
        slot_key = query.data[len("sched_"):]
        slot_label = SCHEDULE_SLOTS.get(slot_key, {}).get("label", "Now")
        await query.edit_message_text(f"Uploading... ({slot_label})")

        session = user_sessions.get(user_id, {})
        publish_at = compute_publish_time(slot_key)

        try:
            loop = asyncio.get_event_loop()
            url, scheduled = await loop.run_in_executor(
                None,
                lambda: upload_video(
                    session["video_path"],
                    session["title"],
                    session["description"],
                    session["tags"],
                    session["hashtags"],
                    publish_at,
                )
            )

            Path(session["video_path"]).unlink(missing_ok=True)
            user_sessions.pop(user_id, None)

            if scheduled:
                utc_dt = datetime.strptime(scheduled, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                est_dt = utc_dt - timedelta(hours=5)
                alm_dt = utc_dt + timedelta(hours=5)
                reply = (
                    f"*Video Scheduled*\n\n"
                    f"EST:    {est_dt.strftime('%b %d at %H:%M')}\n"
                    f"Almaty: {alm_dt.strftime('%b %d at %H:%M')}\n\n"
                    f"{url}"
                )
            else:
                reply = f"*Video Published*\n\n{url}"

            await query.edit_message_text(reply, parse_mode="Markdown")

        except Exception as e:
            logger.exception(e)
            await query.edit_message_text(f"Upload failed: {e}")

    # ── Edit title ──────────────────────────────────────────────────────────
    elif query.data == "edit_title":
        context.user_data["awaiting"] = "title"
        await query.edit_message_text("Enter a new title (max 70 characters):")

    # ── Edit description ────────────────────────────────────────────────────
    elif query.data == "edit_desc":
        context.user_data["awaiting"] = "description"
        await query.edit_message_text("Enter a new description:")

    # ── Cancel ──────────────────────────────────────────────────────────────
    elif query.data == "cancel":
        session = user_sessions.pop(user_id, {})
        Path(session.get("video_path", "")).unlink(missing_ok=True)
        await query.edit_message_text("Cancelled.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    field = context.user_data.get("awaiting")

    if field == "title":
        user_sessions[user_id]["title"] = update.message.text[:70]
        context.user_data.pop("awaiting")
        await update.message.reply_text("Title updated.")
        await render_preview(update, user_id)

    elif field == "description":
        user_sessions[user_id]["description"] = update.message.text
        context.user_data.pop("awaiting")
        await update.message.reply_text("Description updated.")
        await render_preview(update, user_id)

    else:
        await update.message.reply_text("Send me a video file to get started.")

# ──────────────────────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    logger.info("Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
