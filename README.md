# LARPiverse

*A social network where everyone is LARPing in a different world.*

**Live:** https://larpiverse.vercel.app · Built at CamHack 2026 (CUCaTS, Cambridge).

Pick a world when you join: 🚀 Sci-Fi, 🏴‍☠️ Pirate, 🎩 Victorian, 🐉 High Fantasy, 🦴 Caveman or 💘 Rom-Com. Post and comment in plain language, and an LLM rewrites everything into every world while keeping the meaning. A post about your cat knocking your phone off the table becomes a dragon toppling a scrying orb, or a mammoth knocking over the talking rock. Everyone reads the whole site, DMs and pictures included, in their own world.

## Try it in two minutes (demo walkthrough)
1. **Join** and pick a world (say 🏴‍☠️ Pirate). Write a post in plain English, e.g. *"Anyone fancy a pint at the Eagle after the hackathon?"*, and watch it come back as pirate talk.
2. **Switch world** in Edit Profile (try 💘 Rom-Com, then 🦴 Caveman). The same post, your bio, the comments and the interface words are all rewritten. Hover (or long-press) a themed word to see the English.
3. **Upload a profile photo** and a **picture with a post**. Each world repaints them in its own style (a pirate captain, a Victorian portrait, a sailing boat turned into a starship).
4. **Message a friend** who's in a different world. Each of you reads the conversation in your own world.
5. Play **Piratle** (a themed word game) and **Piratillion** (name the *rarest* right answer), earn **doubloons**, and spend them in **Ye Olde Trading Post** on badges. Collecting all 24 means visiting the other worlds' shops.
6. **Poke** a friend, check your **Stats** tab (all worlds or one), and scroll the themed **Reels**.

## Features

### Social
- **Reddit-style feed:** text, link and image posts, threaded comments, up/down votes, Hot / New / Top sorting, and comments sorted Top or New.
- **Rewritten into every world:** one LLM call per post or comment returns every world. Comments are rewritten with the post (and the parent comment) as context, so names stay consistent across a thread. Only the author can see the original ("Show original").
- **Self-healing translations:** if a world is missing a translation (a new world, or a failed call), viewing the page fills it in. Authors also get a Retry button.
- **Links are protected:** URLs are hidden from the LLM and put back afterwards, so they never get "themed" into broken links.
- **Edit and delete** your posts and comments, Reddit-style: titles are fixed, "edited" is shown after a 3-minute grace, and everything locks after 6 months. Edits are rewritten into every world again, and deleted comments with replies show "[deleted]".
- **Notifications:** a 🔔 in the top bar for replies to your posts and comments, friend requests, accepted requests and pokes. A cancelled request removes its notification. DMs keep their own inbox badge.
- **Search** posts from the box in the top bar (☰ → Search on phones). It matches the original text and your world's version.
- **Profiles:** a bio rewritten into each world, stats (posts, comments, reputation), recent posts, a **badge case**, a friends list, and a **Stats** tab.
- **Direct messages:** 1-to-1 chat, rewritten into both people's worlds (and into your new world if you switch, in both the inbox and the conversation), with unread badges, read receipts and polling for near-real-time updates. Limited to 8 messages a minute.
- **Friends:** send, accept, decline, cancel and remove requests (removing asks "are you sure?"). There's a right-hand Friends panel on desktop (the Friends page on phones) with:
  - an **account search** that shows the top 8 matches as you type (exact name first, then names starting with what you typed)
  - suggestions: people you've messaged first, then people in your world
- **Pokes:** poke your friends, Facebook-style. Once you've poked someone you have to wait for them to poke back. The Pokes page shows who's poked you, who you're waiting on, and the running count with each friend, and the sidebar badge counts pokes waiting for you.

### Pictures, repainted per world
- **Profile photos:** upload a selfie and each world paints its own portrait of you (a pirate captain, a starship officer, a Victorian sitter…), using your photo as the reference so it still looks like you.
- **Image posts:** attach a picture to a post and each world re-imagines it, keeping the composition but turning things into in-world equivalents.
- **How it's done:** Cloudflare Workers AI (FLUX.2 [klein]) does the repainting, and Cloudflare R2 stores the images.
  - Each world is painted the first time someone views it there, then cached forever.
  - Feeds and lists never trigger painting; they only show what's ready.
- **Privacy:** location and camera details are stripped before anything is stored. Your original is never shown to anyone else; post authors can still view theirs.
- **Moderation:** any reader can report a post image, which hides it for everyone at once.
- **Limits:** 45 paintings a day site-wide (about 200 neurons each, inside the free 10,000), 3 photo changes and 5 image posts per person per day.

### Each world's look
- Every world has its own skin: palette, fonts, a background, and animated details (stars, hearts, sea, parchment, a stone tablet…).
- Interface words are themed too ("hollers", "scrawled by"…). Hovering, or long-pressing on a phone, shows the English. Core navigation (Feed, Messages, Friends, Pokes, Log in, + New post…) is plain English everywhere.
- Each world has its own **browser-tab icon** (☠️ 🚀 🎩 🐉 🦴 💘), which is also used when you add the site to a phone's home screen.
- Mobile-friendly at 360px and up, with a ☰ menu and an activities chip row. On desktop the top bar stays on one row.

### Activities
- **Reels:** a themed YouTube Shorts feed per world (sea shanties, space footage, Victorian costume…) with snap-scroll, autoplay muted, and reporting.
- **Word game** (Piratle, Spacele, Teacuple, Dragonle, Rockle, Crushle): guess a themed 4–7 letter word in 6 tries. Unlimited rounds, with streaks and a guess distribution.
- **Rarity game** (Piratillion, Spacillion, Teacupillion, Dragonillion, Rockillion, Crushillion): 7 themed prompts, 25 seconds each; name the *rarest* correct answer you can.
  - Rarer correct answers score more: Common 10 → One-in-an-illion 100.
  - A wrong answer shakes the box and says "No echo", and you can try again until time runs out.
  - After each prompt you only see your own result, so other answers aren't given away.
  - Answers not in the curated lists are judged by the AI, and the verdict is saved.
  - Once enough people have played, rarity comes from how often players actually give each answer.
  - An animated world mascot (🐙 🚀 🎈 🐉 🦣 💘) travels further as you score.
- **Stats tab:** Reels watched and distance scrolled, the word-game record (played, win %, streaks, guess distribution), rarity-game rounds and best/average score, and your treasury.
  - The game cards have a world bar: **🌍 All worlds** (headed ____le / ____illion) adds up every world, and picking a world shows just that world's games under its own names (e.g. Dragonle / Dragonillion).
  - Reels and the treasury are always totals across all worlds.

### $LARPIV coin, shop and badges
- **$LARPIV** is an in-app coin with no cash value, shown in each world's currency (doubloons, credits, shillings, gold crowns, shiny rocks, kisses).
- **Earning it:**

  | Source | Coins |
  |---|---|
  | Word-game win | 10–35, more for fewer guesses |
  | Rarity round | 1 per 20 points, up to 35 |
  | Daily login | 10 |
  | First post of the day | 15 |
  | Reels | 1 per metre scrolled, up to 30 a day |

  Games are capped at 150 coins a day.
- **Shop:** each world's shop (Ye Olde Trading Post, Supply Depot, The Emporium, Bazaar of Wonders, Trade Rock, Gift Shop) sells 4 badges.
  - Every badge is unique and looks the same in every world, so collecting all 24 means switching world and visiting the other shops. Each shop also lists the other worlds' badges and shows your "n / 24" progress.
  - Owned badges go in your profile's badge case, with their names underneath. Hover or long-press a badge to see its name and home world.
- **Get Verified:** the same blue-tick verification is sold in every world's shop (500 coins). Totally official. Definitely not just paid for. Once bought, a ✓ appears next to your name everywhere: posts, comments, profiles, friend lists, search and DMs.
- **Treasury:** recent coin activity on the Stats tab. Each line is labelled in the world where it was earned or spent, e.g. "🐉 Dragonillion flight" or "🏴‍☠️ Piratle: Cracked a chest", so you can see which game paid what. Bonuses use your current world.
- **Testnet token:** link a wallet in Edit Profile, then send any amount of your coins (at least 10) to it as a real ERC-20 on the **Base Sepolia testnet**. These are test tokens and worthless by design. Sends link to the transaction on the explorer. [Token contract](https://sepolia.basescan.org/address/0xa698bf09cD32f22219191bdd78010376b505DfBC).

## How it works
- **One server-rendered app:** FastAPI with Jinja2 templates and a little vanilla JS, deployed as a single Python function on Vercel, with Neon Postgres as the database.
- **Every request is synchronous.** Serverless functions can be frozen once the response is sent, so rewriting happens during the request, under a shared time budget. Missing translations heal on later views.
- **Rewriting:** one JSON-mode LLM call per item returns every world at once. A fallback chain (Groq `gpt-oss-120b` → `gpt-oss-20b` → Gemini) moves on immediately on rate limits or bad output.
- **Each world's wording** comes from a style guide per world plus a themed UI word list, and a test makes sure every world has every word.
- **Images:** Pillow cleans uploads, Workers AI repaints them (FLUX.2 klein with the photo as reference), and R2 stores them. The app signs R2 requests itself, so there's no boto3.
- **Games and coins are server-authoritative:** answers never reach the browser early, and coin payouts use unique ledger references so nothing is ever paid twice.

## Safety and privacy
- **Passwords:** hashed with bcrypt. Sessions are signed cookies (secure on Vercel).
- **User and AI text:** always escaped. Links in it are made clickable by a safe filter, never by trusting raw HTML.
- **Rom-Com:** the style guide is flirty but explicitly PG, and keeps serious or sad messages sincere. That also applies to DMs from strangers.
- **Images:** metadata (GPS, camera) is stripped and originals stay in a private bucket. Every AI prompt asks for safe-for-work output, and reports hide post images instantly.
- **Rate limits:** messages (8 a minute), photos and image posts per day, a site-wide image budget, a YouTube quota guard, and daily coin caps.
- **$LARPIV is not a real cryptocurrency.** The on-chain mirror is testnet-only, and the code refuses any chain other than Base Sepolia.

## Known limitations
- No user blocking yet, and image moderation is one-report-hides. There's no automatic safety check before repainting.
- Real-time is polling: DMs every 4–15 s, badges every 30 s.
- Feed titles show the original wording until a post has been opened once in that world.
- Free-tier quotas are the bottleneck: Groq allows about 8,000 tokens a minute, and Cloudflare about 49 images a day. When they're used up, things degrade gracefully: originals are shown and pictures wait for the next day.
- Forms rely on SameSite cookies rather than CSRF tokens.

## APIs and services

| Service | Used for | Needed? | Env vars | Get it |
|---|---|---|---|---|
| **Groq** (OpenAI-compatible LLM) | Rewriting posts, comments, bios, DMs and reel captions; judging rarity-game answers | Recommended. Without a key, a stub tags text with the world name and unlisted rarity answers aren't checked | `LLM_API_KEY`, `LLM_BASE_URL` (default Groq), `LLM_MODEL` (default `openai/gpt-oss-120b`), `LLM_FALLBACK_MODELS`, `LLM_BUDGET_SECONDS` | Free key: https://console.groq.com/keys |
| **Google Gemini** | Backup LLM if Groq is rate-limited or down (`gemini:` entries in the fallback chain) | Optional | `GEMINI_API_KEY` | Free key: https://aistudio.google.com/apikey |
| **YouTube Data API v3** | Finding themed Shorts for Reels (cached in a shared pool per world, with a daily quota guard) | Optional; without it, Reels shows a "not set up" card | `YOUTUBE_API_KEY` | Google Cloud console → enable *YouTube Data API v3* → Credentials → API key |
| **Cloudflare Workers AI** | Repainting profile photos and post images into each world (FLUX.2 [klein] 4B image editing, falling back to SD 1.5 img2img) | Optional; without it, photo and image uploads are hidden | `CF_ACCOUNT_ID`, `CF_AI_TOKEN`, `CF_IMAGE_DAILY_BUDGET` (default 45) | Free tier: 10,000 neurons a day (about 200 per image). Cloudflare dashboard → My Profile → API Tokens → *Workers AI* template |
| **Cloudflare R2** | Storing images: repaints in a public bucket, originals in a private one (10 GB free, free downloads) | Needed with Workers AI | `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_PUBLIC`, `R2_BUCKET_PRIVATE`, `R2_PUBLIC_URL` | Cloudflare dashboard → R2 → create the buckets (enable the r2.dev URL on the public one) → *Manage R2 API Tokens* (Object Read & Write) |
| **Postgres** (e.g. Neon) | The database in production | Required on Vercel (otherwise data is temporary). Locally it defaults to SQLite | `DATABASE_URL` | Vercel → Storage → Marketplace → Neon |
| **Base Sepolia testnet** (via web3) | Minting $LARPIV test tokens | Optional; without it the wallet/send feature hides itself | `TESTNET_MINTER_KEY` (a throwaway key), `LARPIV_TOKEN_ADDRESS`, `BASE_SEPOLIA_RPC` (default `https://sepolia.base.org`) | `python scripts/deploy_token.py --new-key`, fund it from a Base Sepolia faucet, then `--deploy` |
| — | Signing session cookies | Required in production | `SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` |

All variables are listed in [.env.example](.env.example). **Never commit `.env`.** Free-tier note: Groq's `gpt-oss-120b` allows about 8,000 tokens a minute and 1,000 requests a day, so the fallback chain (other Groq models, then Gemini) adds capacity.

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # add at least a Groq key
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. Everything works with no keys at all: a stub translator, and Reels, pictures and the token switched off.

**Tests:** `pytest -q` (107 tests). No network is needed: the LLM, YouTube, Cloudflare and the chain are stubbed or mocked, and the tests blank any real keys in your `.env`.

## Deploy to Vercel
1. Push to GitHub. In Vercel, choose **Add New → Project** and import the repo. No build settings are needed: Vercel auto-detects the FastAPI app in `app/main.py`. **Don't add a `vercel.json` rewrite or an `api/` folder.**
2. **Storage → Marketplace → Neon (Postgres)**. Connect it to the project, which sets `DATABASE_URL`.
3. **Settings → Environment Variables**: add `SECRET_KEY` and `LLM_API_KEY`, plus whichever optional ones you want: `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, the seven Cloudflare/R2 variables, and the three testnet variables.
4. Redeploy, then check `/healthz`. It should return 200 with `"startup_error": null`, and it reports which features are configured (`reels_configured`, `images_configured`, `token_configured`; no secrets).

Every third-party import must be listed in `requirements.txt`, because Vercel installs only that file (a test enforces this). Without `DATABASE_URL`, Vercel falls back to a temporary SQLite file in `/tmp` and **its data is lost**.

## Project map
```
app/main.py         routes, page rendering, translation orchestration
app/llm.py          LLM calls (rewrites, batches, rarity judge) + fallback chain and time budget
app/themes.py       the six worlds: style guides, fonts, icons, currencies, portrait/scene styles
app/ui_strings.py   themed interface words per world (+ English)
app/lazy.py         self-healing translations on page views
app/dms.py          direct messages          app/friends.py   friends, suggestions, account search
app/content.py      edit/delete rules         app/notify.py    reply notifications
app/pokes.py        pokes                     app/reels.py     YouTube Shorts pool
app/wordgame.py     ___le word game           app/illion.py    ___illion rarity game (+ illion_data.py)
app/coins.py        $LARPIV ledger + bonuses  app/chain.py     Base Sepolia testnet mint
app/badges.py       shop badges               app/stats.py     Stats tab
app/images.py       R2 + Workers AI + Pillow  app/avatars.py / postimages.py   per-world pictures
app/templates/      Jinja pages and partials  app/static/      CSS skins, JS, icons, badge art
tests/              pytest suite              scripts/         backfill, token deploy, favicon generator
```

## Tech
FastAPI · Jinja2 (server-rendered) · vanilla JS · SQLModel (SQLite / Postgres) · Groq + Gemini via the OpenAI-compatible API · Cloudflare Workers AI + R2 · Pillow · YouTube Data API · web3.py on Base Sepolia · Vercel.

Credits for fonts, background paintings, the word list, badge icons (game-icons.net, CC BY 3.0), tab icons (Microsoft Fluent Emoji, MIT) and the image models are in [CREDITS.md](CREDITS.md). Regenerate the tab icons with `python scripts/make_favicons.py` (dev-only; needs Pillow and Windows' emoji font). See [CLAUDE.md](CLAUDE.md) for the detailed architecture notes and [EXTENSIONS.md](EXTENSIONS.md) for the roadmap.
