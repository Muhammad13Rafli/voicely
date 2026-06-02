"""
Voicely Telegram Bot — Voice note → Transcript + Summary
Connects to Modal A100 for GPU inference.
"""
import asyncio
import io
import os
import sys

import modal
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Config from environment
BOT_TOKEN = os.environ.get("VOICELY_BOT_TOKEN")
if not BOT_TOKEN:
    print("Error: VOICELY_BOT_TOKEN not set")
    sys.exit(1)

MODAL_APP = os.environ.get("MODAL_APP_NAME", "voicely")
VoicelyInference = modal.Cls.from_name(MODAL_APP, "VoicelyInference")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    await update.message.reply_text(
        "Voicely — AI Voice Transcriber & Summarizer\n\n"
        "Kirim voice note atau audio file, gw bakal:\n"
        "1. Transcribe jadi text\n"
        "2. Buat summary + action items\n\n"
        "Commands:\n"
        "/start — info\n"
        "/lang id|en|auto — bahasa output (default: id)\n"
        "/full — toggle full transcript\n"
        "/stats — info processing\n"
    )


async def set_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set output language."""
    if not context.args:
        await update.message.reply_text("Usage: /lang id|en|auto")
        return
    lang = context.args[0].lower()
    if lang not in ("id", "en", "auto"):
        await update.message.reply_text("Pilih: id (Indonesia), en (English), auto")
        return
    context.user_data["lang"] = lang
    await update.message.reply_text(f"Output language: {lang}")


async def toggle_full(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Toggle full transcript display."""
    show_full = context.user_data.get("show_full", False)
    context.user_data["show_full"] = not show_full
    status = "ON" if not show_full else "OFF"
    await update.message.reply_text(f"Full transcript: {status}")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await process_audio(update, context, is_voice=True)


async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await process_audio(update, context, is_voice=False)


async def process_audio(update: Update, context: ContextTypes.DEFAULT_TYPE, is_voice: bool):
    """Download audio → send to Modal → return results."""
    msg = update.message
    status_msg = await msg.reply_text("Processing audio...")

    try:
        # Download audio
        if is_voice:
            file = await msg.voice.get_file()
        elif msg.audio:
            file = await msg.audio.get_file()
        elif msg.document and msg.document.mime_type and "audio" in msg.document.mime_type:
            file = await msg.document.get_file()
        else:
            await status_msg.edit_text("Kirim voice note atau audio file.")
            return

        audio_buffer = io.BytesIO()
        await file.download_to_memory(audio_buffer)
        audio_buffer.seek(0)
        raw_bytes = audio_buffer.read()

        await status_msg.edit_text("Transcribing & summarizing... (GPU processing)")

        # Call Modal
        lang = context.user_data.get("lang", "id")
        show_full = context.user_data.get("show_full", False)

        inference = VoicelyInference()
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: inference.process_audio.remote(raw_bytes, language=None, lang=lang),
        )

        # Format response
        duration = result["total_time"]
        mins = int(result["duration_sec"]) // 60
        secs = int(result["duration_sec"]) % 60

        parts = [f"Summary ({mins}m{secs}s audio, {duration}s processing)\n"]
        parts.append(result["summary"])

        if show_full:
            transcript = result["transcript"]
            if len(transcript) > 3000:
                transcript = transcript[:3000] + "\n... (truncated)"
            parts.append(f"\nFull Transcript:\n{transcript}")

        response = "\n".join(parts)

        # Split if too long for Telegram
        if len(response) > 4000:
            chunks = []
            while len(response) > 4000:
                split_at = response.rfind("\n", 0, 4000)
                if split_at == -1:
                    split_at = 4000
                chunks.append(response[:split_at])
                response = response[split_at:].lstrip("\n")
            chunks.append(response)
            await status_msg.edit_text(chunks[0])
            for chunk in chunks[1:]:
                await msg.reply_text(chunk)
        else:
            await status_msg.edit_text(response)

    except Exception as e:
        await status_msg.edit_text(f"Error: {str(e)[:200]}")


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("lang", set_lang))
    app.add_handler(CommandHandler("full", toggle_full))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.AUDIO, handle_audio))
    app.add_handler(MessageHandler(filters.Document.MimeType("audio"), handle_audio))

    print("Voicely bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
