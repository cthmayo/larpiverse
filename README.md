# LARPiverse

*A social network where everyone is LARPing in a different world.*

Pick a world when you join: 🚀 Sci-Fi, 🏴‍☠️ Pirate, 🎩 Victorian, 🐉 High Fantasy, 🦴 Caveman or 💘 Rom-Com. Post and comment in plain language. An LLM rewrites everything into every world while keeping the meaning, so a post about your cat knocking your phone off the table becomes a tale of a dragon toppling a scrying orb, or a mammoth knocking over talking rock. Comments are rewritten using the post as context, so names and places stay consistent throughout a thread.

Built at CamHack 2026.

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # add a free Groq key from https://console.groq.com/keys
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. With no API key, a stub translator just tags the text with each theme name.

Tests: `pytest -q`

## Deploy to Vercel
1. Push to GitHub. In Vercel, choose **Add New → Project** and import the repo. No build settings are needed (Vercel auto-detects the FastAPI app in `app/main.py`).
2. **Storage → Marketplace → Neon (Postgres)**. Connect it to the project; this sets `DATABASE_URL`.
3. Under **Settings → Environment Variables**, add `LLM_API_KEY`, `SECRET_KEY` (a long random string), and optionally `LLM_MODEL` / `LLM_BASE_URL`.
4. Redeploy.

Without `DATABASE_URL`, Vercel falls back to a temporary SQLite file in `/tmp`, and **its data is lost**.

## $LARPIV
Winning games earns the in-app coin $LARPIV (no cash value). Players can link a wallet and mint their coins as a real ERC-20 on the **Base Sepolia testnet** (test tokens, worthless by design): [token contract](https://sepolia.basescan.org/address/0xa698bf09cD32f22219191bdd78010376b505DfBC).

## Tech
FastAPI · Jinja2 · SQLModel (SQLite / Postgres) · Groq `openai/gpt-oss-120b` via the OpenAI-compatible API · Vercel.

See [CLAUDE.md](CLAUDE.md) for architecture and [EXTENSIONS.md](EXTENSIONS.md) for the roadmap.
