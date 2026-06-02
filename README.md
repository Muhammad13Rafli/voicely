# Voicely

**Open-source AI voice recorder, transcriber & summarizer.**

Send a voice note → get a transcript + structured summary with action items. Powered by Whisper large-v3 and Qwen2.5-7B running on GPU via [Modal](https://modal.com).

> A free, self-hostable alternative to Plaud Note, Otter.ai, and Fireflies.ai — without the $179 device or $10/month subscription.

---

## Features

- **Voice-to-text** — Whisper large-v3, 100+ languages, ~100x realtime speed
- **Smart summaries** — Qwen2.5-7B generates bullet-point summaries + action items
- **Telegram bot interface** — send a voice note, get results in seconds
- **Auto-scaling GPU** — Modal spins up A100 on demand, scales to zero when idle (pay only when processing)
- **Multi-language** — output in Indonesian, English, or auto-detect

## How It Works

```
User sends voice note (Telegram)
        ↓
Bot downloads audio (Raspberry Pi / any server)
        ↓
Audio sent to Modal A100 GPU
        ↓
Whisper transcribes → text
        ↓
Qwen2.5 summarizes → bullet points + action items
        ↓
Response sent back to user
```

**Cost:** ~$0.003 per voice note (only charged when GPU is active)

## Quick Start

### Prerequisites

- Python 3.11+
- [Modal](https://modal.com) account (free tier: $30/month credits)
- Telegram bot token ([@BotFather](https://t.me/BotFather))

### 1. Install dependencies

```bash
pip install modal python-telegram-bot
```

### 2. Authenticate with Modal

```bash
modal setup
```

### 3. Deploy the GPU backend

```bash
modal deploy modal_app.py
```

This deploys Whisper + Qwen2.5-7B to a Modal A100 GPU. First deploy takes ~2 minutes (builds Docker image). Models are cached — subsequent cold starts take ~3 minutes.

### 4. Set up the Telegram bot

```bash
export VOICELY_BOT_TOKEN="your-telegram-bot-token"
python bot.py
```

### 5. Send a voice note to your bot!

The bot will transcribe your audio and return a structured summary.

## Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Show help |
| `/lang id` | Set output to Indonesian |
| `/lang en` | Set output to English |
| `/lang auto` | Auto-detect language |
| `/full` | Toggle full transcript display |

## Architecture

```
┌──────────────────┐     ┌──────────────────────────────┐
│  Telegram Bot    │     │  Modal (GPU Cloud)           │
│  (any server)    │────▶│                              │
│                  │     │  ┌────────────────────────┐  │
│  - Receive audio │     │  │ A100 40GB              │  │
│  - Format output │     │  │                        │  │
│  - Send response │     │  │  Whisper large-v3 (3GB)│  │
│                  │◀────│  │  Qwen2.5-7B     (4GB)  │  │
│                  │     │  └────────────────────────┘  │
└──────────────────┘     │                              │
                         │  Auto-scale to zero when idle│
                         └──────────────────────────────┘
```

**Why Modal?**
- No GPU server management — just deploy and go
- Pay per second of GPU time (~$1.10/hr A100, only when active)
- Scales to zero — $0 when no one is sending voice notes
- Models cached in persistent volume — no re-download

**Why split bot + GPU?**
- Bot runs on any cheap server (Raspberry Pi, VPS, $5/month server)
- GPU only spins up when needed
- Keep your GPU costs near zero for light usage

## Run as a Service (Linux)

```bash
# Create systemd service
cat > ~/.config/systemd/user/voicely-bot.service << 'EOF'
[Unit]
Description=Voicely Telegram Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/voicely
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=10
Environment=VOICELY_BOT_TOKEN=your-token-here

[Install]
WantedBy=default.target
EOF

# Enable and start
systemctl --user daemon-reload
systemctl --user enable voicely-bot
systemctl --user start voicely-bot
```

## Cost Breakdown

| Usage | Monthly Cost |
|-------|-------------|
| 10 voice notes/day (1 min each) | ~$1-2 |
| 50 voice notes/day | ~$5-10 |
| 100 voice notes/day | ~$10-20 |
| Idle (no usage) | $0 |

*Based on Modal A100 40GB pricing: ~$1.10/GPU-hour, only charged when active.*

## Tech Stack

- **[Modal](https://modal.com)** — Serverless GPU infrastructure
- **[Whisper large-v3](https://github.com/openai/whisper)** — Speech-to-text (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper))
- **[Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)** — Text summarization
- **[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot)** — Telegram bot framework

## Roadmap

- [ ] WhatsApp bot integration
- [ ] Discord bot integration
- [ ] Real-time streaming transcription
- [ ] Speaker diarization (who said what)
- [ ] Export to Notion, Obsidian, Google Docs
- [ ] Web UI dashboard
- [ ] Fine-tuned summarization model
- [ ] Meeting action item extraction with reminders

## Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

MIT License — see [LICENSE](LICENSE) for details.

## Acknowledgments

- [OpenAI Whisper](https://github.com/openai/whisper) for the speech recognition model
- [Qwen Team](https://github.com/QwenLM) for the LLM
- [Modal](https://modal.com) for making GPU infrastructure accessible
- [Plaud Note](https://plaud.ai) for the product inspiration

---

**Star this repo if you find it useful!**
