# LARPiverse: project brief for Claude

CamHack 2026 project (CUCaTS hackathon, 28–29 Nov 2026, Cambridge Guildhall). Provisional title: **LARPiverse**.

## Concept
A Reddit-style social network where every user lives in a different themed world.
- On sign-up the user picks a **theme**. Worlds: **Sci-Fi, Pirate, Victorian, High Fantasy, Caveman, Rom-Com** (Rom-Com's style guide is flirty but explicitly PG, never pushy, and keeps serious or sad messages sincere; keep that guardrail, since it also applies to DMs from strangers). It can be changed later in Settings.
- Users write posts and comments in plain language. These are stored in one central database and can be **upvoted, downvoted and commented on** (threaded comments). There are accounts with username and password.
- **The twist:** every post and comment goes through an LLM that **rewrites the text into every theme** while keeping the basic meaning. Each user reads the whole site in their own theme.
- **Consistency:** when a comment is rewritten, the LLM is also given that theme's version of the post (and of the parent comment, if it's a reply). Names and in-world terms then stay the same across a thread, e.g. "Bob" becomes the same pirate name everywhere.
- Original text is visible **only to its author** ("Show original" toggle).

Current scope is **basic functionality only**: text posts, login, posting, comments, votes, theme rewriting. Everything else is polish and goes in [EXTENSIONS.md](EXTENSIONS.md).

## Stack and decisions
- Python 3.12, **FastAPI**, Jinja2 server-rendered templates, vanilla JS (`app/static/app.js`) for voting. **No Node** (it isn't installed on the dev machine; the user chose a Python-only stack).
- **SQLModel** on SQLite locally (`larpiverse.db`). In production, **Postgres** via `DATABASE_URL` (Neon from the Vercel Marketplace). `postgres://` URLs are normalised to `postgresql+psycopg://` in `app/db.py`. Tables are made with `create_all` (no migrations yet; adding a column means deleting the local DB or adding Alembic).
- **LLM:** Groq free tier, `openai/gpt-oss-120b`, through the `openai` SDK at an OpenAI-compatible base URL. Switch provider by setting env vars only (Gemini and OpenRouter both work).
- **Hosting target: Vercel**, as serverless Python. Vercel's FastAPI preset auto-detects `app/main.py` (top-level `app`) and sends every request to it. **Do not add a `vercel.json` rewrite or an `api/` folder**: a rewrite to `/api/index` makes every page 404. Python version is pinned in `.python-version`. Because functions can freeze after the response is sent, **rewriting runs during the request** (no background tasks). Groq takes about 1–3 s. Sessions use signed cookies (Starlette `SessionMiddleware`), so the server keeps no state.
- Passwords: `bcrypt`.

## Layout
```
app/main.py      routes + translation orchestration (run_post_translation / run_comment_translation)
app/db.py        engine + models: User, Post, PostTranslation, Comment, CommentTranslation, Vote
app/auth.py      hashing + session helpers
app/llm.py       translate_post / translate_comment: ONE call returns JSON for all themes
app/themes.py    THEMES dict (key -> name, emoji, LLM style guide, Google Fonts query)
app/ui_strings.py  themed UI words per theme + UI_EN (English); ui()/ui_text()/ui_count() in templates
app/templates/   Jinja templates (_macros.html has votebox + status note)
app/static/      style.css (layout + variables), skins.css (one skin per world), app.js (votes, long-press tooltips),
                 themes/ (public-domain background paintings, see CREDITS.md)
tests/           pytest; stub LLM (no key) + monkeypatched failures
```

## How translation works
- On submit, the post is saved with `status=pending`. Then `llm.translate_post(title, body, themes)` makes one JSON-mode call that returns `{theme: {title, body}}`. Each theme is stored as a `PostTranslation` row and the status becomes `done`.
- Comments go through `llm.translate_comment(body, context, themes)`, where `context[theme] = {post_title, post_body, parent}` holds the already-rewritten texts.
- If it fails (rate limit, bad JSON), status becomes `failed` and the original text is shown with a warning. The author sees a **Retry** button (`POST /p/{id}/retry`, `POST /c/{id}/retry`). Retry only rewrites the **missing** themes, so after a new theme is added the author can fill in old posts. Readers see the original text until then.
- If `LLM_API_KEY` is empty, a **stub** prefixes `[Theme Name]` to the text, so the app and tests run offline.
- **Fallback chain:** `llm.models()` is `LLM_MODEL` followed by `LLM_FALLBACK_MODELS` (default `openai/gpt-oss-20b,gemini:gemini-flash-lite-latest,gemini:gemini-3.5-flash`). Entries prefixed `gemini:` go to Google's OpenAI-compatible endpoint with `GEMINI_API_KEY`, so they survive a Groq-wide outage or a revoked key. Entries whose key isn't set are skipped (`llm.PROVIDERS`, `llm._resolve`). `_with_fallback` tries each model in order. Any API error (429, outage, withdrawn model) or unusable output (bad JSON, a missing theme) moves on to the next. The SDK's `max_retries=0`, so a rate limit fails over straight away. Each Groq model has its own free quota, so the fallbacks also add capacity. Gemini: prefer `*-latest` aliases (`gemini-2.5-flash` returned 404 'no longer available to new users' on 2026-11-28, and newer non-lite Flash models often return 503 'high demand' on the free tier). Models get withdrawn (llama-3.3-70b disappeared in 2026), so check `/healthz` and Groq's model list if every model starts failing.
- **Time budget:** the whole chain shares `LLM_BUDGET_SECONDS` (default 8s). Each attempt's timeout is capped to the time left, and when it runs out the remaining models are skipped and the item is saved as `failed` (shown untranslated, with Retry). This exists because requests are synchronous on Vercel: a request killed mid-rewrite used to leave a saved DM but an error in the browser ("Couldn't send" while it had in fact sent). dm.js also double-checks via a poll before reporting a failed send (it matches `data-original` on your own bubbles).
- Free-tier limits, measured on 2026-11-28 for gpt-oss-120b: **8,000 tokens/min** (the tight one) and **1,000 requests/day**. A post costs about 1.6k tokens, which is about 4–5 posts a minute across the whole site; comments cost more because of the context. There's also a daily token cap; see console.groq.com/settings/limits. That's one call per post or comment, whatever the number of themes.

## Profiles
- Tables `Profile` (user_id PK, original `bio` ≤300, `status`) and `ProfileTranslation` (user_id, theme, bio). They are **separate tables on purpose**: `create_all` creates new tables but never adds columns to existing ones, and production Postgres already has `user`. Any future change to an existing table needs a manual `ALTER TABLE` (or Alembic).
- `llm.translate_bio` (first person, keep facts, no invented backstory). `run_bio_translation` fills missing themes. Saving a bio (`POST /settings/bio`) **deletes all old translations first**, so no world keeps a stale version. An empty bio deletes the profile.
- `/u/{username}` (case-insensitive) shows the bio in the viewer's world, home world, join date, stats (posts, comments, reputation = sum of votes on their posts and comments) and their 10 newest posts via the shared `post_row` macro. The owner gets Edit, Show original and Retry (`POST /u/{name}/retry`). Usernames everywhere link to `/u/…` (`user_link` macro).
- 404s: browsers (Accept: text/html) get a themed `404.html`; API/JSON callers keep FastAPI's JSON.

## Links
- **Link posts:** `/submit` takes an optional `link`. `links.normalize_url` accepts only http(s), adds `https://` to bare domains, and rejects `javascript:`/`data:`/`mailto:` and anything with spaces or no dotted host. The URL is stored in `PostLink` (post_id PK, url), a new table for the same no-migration reason as profiles. Feed titles of link posts open the URL in a new tab with `↗ domain`, and the post page shows a themed link box.
- **URLs in text** (post bodies, comments, bios) are rendered with the `|linkify` Jinja filter: it escapes everything, then wraps http(s) URLs in `<a class="ext-link" target="_blank" rel="noopener noreferrer nofollow ugc">`. Never use `|safe` on user/LLM text, use `|linkify`.
- **The LLM never sees URLs.** `links.protect` swaps them for `⟦URLn⟧` tokens before rewriting (the system prompt says to copy tokens verbatim). `links.restore` puts them back, and `with_missing_appended` re-adds any link the model dropped. This stops worlds from "theming" a URL into a broken one.

## DMs (direct messages)
- Tables: `Conversation` (one row per pair, `user_a_id < user_b_id`, plus `a_/b_last_read_id` for unread counts and read receipts), `Message`, `MessageTranslation`. Logic lives in `app/dms.py`, and routes are in main.py under "direct messages".
- **Translation:** a message is rewritten only into the **two participants' current worlds** (`llm.translate_message`, with the last 4 themed messages as context for name consistency, and URLs shielded as for posts). If a viewer switches world, opening the chat runs `dms.backfill`: one `llm.translate_messages_batch` call for up to 20 messages missing their world. Older ones show the original. The **inbox** does the same for each conversation's newest message (`dms.backfill_previews`: one `llm.translate_previews_batch` call, up to 20, 6s budget, cached as `MessageTranslation`), so previews are in your new world too.
- **Real-time is polling** (no websockets on Vercel serverless). `static/dm.js` polls `/messages/{id}/poll?after=` every 4s (15s after a quiet minute, paused while the tab is hidden), appends server-rendered bubbles (`_bubbles.html`), dedupes by id, and updates "Seen" and the badge. Sending is `fetch` with header `X-Requested-With: fetch`, which returns JSON with bubble HTML. Without JS it's a plain form POST and redirect. The first message to someone posts to `/messages/with/{name}`, which creates the conversation (none exists before).
- The top-bar inbox icon is per world (`THEMES[...]["inbox_icon"]`), and its badge is `unread_total` (one query in `render()`), refreshed every 30s by app.js.
- **Limits:** 1000 characters per message, **8 messages a minute per user** (429 with a themed `slow_down` message), so one person can't drain the shared free LLM quota.
- Routes that return JSON from an HTML route must return `JSONResponse(...)`, not a dict.

## Activities panel & Reels
- `base.html` has a left **Activities** panel (sticky column at ≥1100px, chip row below that, hidden on full-height chat/reels pages, which are reachable from ☰). Entries: Feed, Messages, Friends (narrow screens), Reels, the two games and the Shop (the "coming soon" slot was removed at the user's request). Names are per world (`act_*` UI keys).
- **Reels** (`app/reels.py`, `/reels`, `/reels/more`, `/reels/{id}/report`): YouTube Shorts per world. Only YouTube is viable (TikTok search is researcher-only; Instagram hashtag search needs Meta App Review and excludes Reels until Feb 2027). Search costs 100 of YouTube's 10k daily units, so videos live in a **shared per-world pool** (`ReelVideo`). It's topped up with one `search.list` (from `THEMES[...]["reel_queries"]` + `#shorts`, `safeSearch=strict`, embeddable) plus one `videos.list` (keeps ≤90s, public, embeddable, not age-restricted, not blocked in GB). Refills happen when the pool is thin or stale, with a **2-min cooldown per world** and a **daily budget guard of 8,000 units** (`ApiUsage`). Captions are one batched LLM call per batch, cached on the row.
- `static/reels.js`: snap-scroll feed, **only the visible slide has a live YouTube player** (thumbnails otherwise), autoplay muted plus a sound toggle (postMessage `mute`/`unMute`), loads more 3 from the end, ↑/↓ keys, report button. It listens for the player's `onError` and auto-skips videos that became unavailable. Seen ids live in sessionStorage.
- Needs `YOUTUBE_API_KEY`. Without it `/reels` shows a themed "not set up" card and `/healthz` reports `reels_configured: false`. Tests mock `httpx.get` in `app.reels`, so never hit the real API in tests.

## Word game (`/words`)
- Wordle-style mechanics, but our own name and look per world (`act_words`: Spacele / Piratle / Teacuple / Dragonle / Rockle / Crushle, i.e. "___le" names). Don't call it "Wordle", which is a NYT trademark.
- Answers come ONLY from `app/wordlists.py` (themed, 4–7 letters, ~70–80 per world). Guesses can be any word in `app/data/words.txt` (public-domain ENABLE list, 4–7 letters) or a themed answer. A test checks every answer is valid.
- **Server-authoritative** (`app/wordgame.py`): the answer stays on the server until the round ends. `score()` does the two-pass repeated-letter logic. Each round is a `WordGame` row. A guess always applies to the caller's own latest round in their world, identified by user id, or by `anon_key` in the signed session for logged-out players. The last 20 answers aren't repeated. Rounds are unlimited (`POST /words/new`).
- UI: `templates/words.html` + `static/words.js` (grid, on-screen + physical keyboard, flip/shake, share as 🟢🟡⚫). Tile colours are `--w-hit/--w-near/--w-miss` per world in skins.css. Only apply per-world tile backgrounds to `.tile:not(.filled)`, or they hide the result colours.

## -illion rarity game (`/illion`, `app/illion.py`)
- Krillion-style mechanic (name the RAREST correct answer) with our own names: `act_illion` = Spacillion / Piratillion / Teacupillion / Dragonillion / Rockillion / Crushillion 💘. Don't call it Krillion.
- A round = 7 prompts from the player's world (`app/illion_data.py`, 12 per world, curated answers with aliases `A=alias` and a starting tier `#c|u|r|d|o`), 25s each (server-enforced from `IllionRound.prompt_started_at`, +5s grace). Points: c10 u30 r60 d85 o100, max 700. No repeats from the last 2 rounds.
- Matching: `illion.norm` (lowercase, no accents/punctuation/leading article, simple singular), aliases, difflib typo tolerance ≥0.88. Unlisted answers go to `llm.judge_answer` (own strict system prompt, 6s budget) and the verdict is cached in `IllionAnswer` (tier `x` = wrong), so each new answer costs one LLM call ever. AI down = 'unchecked', 0 points.
- **Crowd rarity:** once a prompt has ≥30 valid `IllionPick`s, an answer's tier is its share (>20% c, >8% u, >3% r, >1% d, else o), overriding curated/AI tiers.
- Answers are never sent before you answer; `step` in `POST /illion/answer` stops double submits. Leaving mid-round = 'abandoned'. Coins: 1 per 20 points (max 35), shared 150/day cap, ref `illion:<id>`. Stats card on the Stats tab.
- Mascot + direction + unit per world in `THEMES[...]["illion_mascot"/"illion_dir"/"illion_unit"]`; track colours `--track-a/--track-b` in skins.css.

## Stats (`app/stats.py`, profile "Stats" tab at `/u/{name}/stats`)
- **Reels:** `reels.js` counts reels activated plus scroll distance, and posts `{watched, px}` to `POST /reels/stats` every 15s and via `sendBeacon` on hide/pagehide (logged-in only). The server clamps each report (≤100 reels, ≤250k px) and stores totals in `ReelStats`. Distance is shown in metres (1 CSS px = 1/96 inch).
- **Word game:** computed from `WordGame` history (no extra table). Completed = won + lost + abandoned. **Leaving a round after guessing = 'abandoned' and counts as a loss** (so streaks can't be protected by skipping). Leaving untouched = 'skipped' (ignored by stats, still used by the don't-repeat-answers rule). Current streak = wins since the last loss; also shows best streak and the guess distribution. `/words/guess` returns `streak`/`best_streak` when a round ends.
- The two game cards are headed **`____le`** and **`____illion`** with a "🌍 all worlds" tag, the same in every world (PLAIN_KEYS `stats_words_heading`/`stats_illion_heading`/`stats_all_worlds`), because the stats count games from every world. Don't use "Wordle" (NYT trademark). A **world filter bar** (`nav.world-filter#games`) above them switches between "All worlds" and one world (`/u/{name}/stats?world=<key>#games`; `stats.word_stats`/`illion_stats` take an optional `theme`, and an unknown world falls back to all). The scope tag shows the selected world, and a single world's tab uses that world's own game names and mascot (`world_names`: Piratle / Piratillion…), while All worlds keeps ____le / ____illion. Reels and Treasury aren't recorded per world, so they're always totals. Note: the global phone `nav { justify-content: flex-end }` rule is overridden for this bar.
- Tabs: `_profile_tabs.html` (Profile | Stats), shown in the VIEWER's world.

## Coins: $LARPIV (`app/coins.py`, `app/chain.py`)
- **In-app coin, NOT a real cryptocurrency.** It's a DB ledger (`CoinTx`, balance = SUM, unique `ref` so nothing pays twice) with no cash value. A real tradeable token was rejected on purpose: UK FCA crypto financial-promotion and custody rules, bot farming of unlimited rounds, a hot key on Vercel, and wallet friction. Don't turn it into one without legal advice.
- Earned by winning word rounds: 10 + 5 × (6 − guesses), so 35 for a 1-guess win and 10 for a 6-guess win. Logged-in players only, **capped at 150/day** to stop farming. Shown in each world's currency (`THEMES[...]["coin_name"/"coin_icon"]`: doubloons, credits, shillings, gold crowns, shiny rocks, kisses). There's a top-bar balance chip and a Treasury card on the Stats tab. Treasury lines are labelled in the world where they were EARNED or SPENT (`coins.tx_labels`). The world comes from the WordGame/IllionRound in the ref, or the badge's world, with its emoji, e.g. '🐉 Dragonillion flight', '🐉 Dragonle: Solved a rune riddle'. Bonuses and wallet sends use the viewer's world.
- **Testnet mirror:** `contracts/LarpivToken.sol` (ERC-20 "LARPiverse Coin"/LARPIV, 0 decimals, owner-only mint) on **Base Sepolia (84532)**. Players link an EVM address in Settings (`Wallet`). `POST /coins/bridge` mints their whole balance on-chain and debits the ledger. Minimum 10, cooldown 10 min, claimed before minting so a double-click can't mint twice. A failed mint keeps the coins.
- **Deployed (2026-11-28):** LARPiverse Coin (LARPIV) on Base Sepolia at `0xa698bf09cD32f22219191bdd78010376b505DfBC` (https://sepolia.basescan.org/address/0xa698bf09cD32f22219191bdd78010376b505DfBC). Minter/owner `0xb81EE8983d887A9A34Fb9aC8E158F3B4B1762538` (throwaway testnet key, only in `.env` and Vercel env; top it up from a Base Sepolia faucet if mints start failing; a mint costs ~0.0000004 test ETH).
- **Guardrail:** `chain.web3()` raises unless the RPC's chain id is 84532, so nothing can ever mint on a mainnet. Env: `TESTNET_MINTER_KEY` (throwaway key, `scripts/deploy_token.py --new-key`), `LARPIV_TOKEN_ADDRESS`, `BASE_SEPOLIA_RPC`. Without them the bridge UI hides itself. Deploy with `scripts/deploy_token.py --deploy` (needs dev-only `py-solc-x`; the server only needs `web3`). Tests mock `chain.mint`/`configured`, so never hit the chain in tests.

## Edit/delete, notifications, search
- **Edit/delete (`app/content.py`, state in `ContentState`, a new table):**
  - Reddit-like: titles can't be edited, but post bodies and comments can.
  - An edit within 3 minutes of posting isn't marked; after that it shows "edited".
  - Editing and deleting **lock after 180 days** (`EDIT_LOCK`, Reddit's archive age).
  - An edit deletes the item's translations and re-runs `run_post_translation`/`run_comment_translation`.
  - A deleted post keeps its title but drops its author and body. It leaves the feed, profile and search (`content.deleted_post_ids()` subquery), and its comments stay.
  - A deleted comment shows "[deleted]" if it has replies, and is pruned otherwise.
  - Routes: `GET/POST /p|c/{id}/edit`, plus `GET /p|c/{id}/delete` (confirm page) and `POST` to delete.
- **Notifications (`app/notify.py`, `Notification` table):** created in `add_comment`. A reply to a post notifies the post's author and a reply to a comment notifies that comment's author, never yourself. There's a 🔔 badge in the topbar (`notify_total` in `render()`, and `/messages/unread` returns `notifications` for app.js's 30s refresh). `/notifications` marks everything read AFTER rendering. **Friend requests, accepted requests and pokes** also notify, via the `SocialNotification` table (separate because `Notification` requires post/comment ids): `notify.social()` is called from `friends.send/accept` and `pokes.poke`, an unread duplicate from the same person is bumped rather than repeated, and a cancelled or declined request withdraws its notification. The page merges both kinds, newest first. DMs are NOT in the bell (the inbox badge covers them).
- **Search (`/search?q=`):** `ilike` on the original title/body OR the viewer's world `PostTranslation` (escaped `%`/`_`), excluding deleted posts, newest first, max 30. There's a box in the desktop topbar, and a Search link in the ☰ menu on phones.
- These service screens use plain English (like Friends).

## Shop, badges & bonuses (`app/badges.py`, `/shop`)
- 4 badges per world (prices 50/100/200/400), defined in `badges._BADGES`. Art is from **game-icons.net (CC BY 3.0, credited in CREDITS.md)** in `static/badges/<id>.svg`, with the black background square stripped so CSS `mask` can colour the shape. Medal colours per world are `.medal-<theme>` in style.css (`_badge.html` macro; import it `with context`, since it uses `url_for`).
- `POST /shop/buy/{id}`: only your CURRENT world's shop sells to you, and badges you own stay in your case after switching. Payment is `CoinTx(-price, reason="badge", ref="badge:{uid}:{id}")` plus `BadgeOwned` in one commit (both unique, so no double charge). Badge case is on the profile page, visible to everyone (count shown as `n / 24`). Badges are unique and look the same in every world. The shop also lists the other worlds' badges (greyed if not owned) so players know to visit them, by switching world in Settings. Medals show `name · world` on hover/long-press (reusing `.ui[data-en]`). The class is `.medal-name`, NOT `.badge-name`, which is the topbar world label and is hidden on phones.
- **Verified (the joke blue tick):** `badges.VERIFIED` (id `verified`, 500 coins) is sold in EVERY world's shop: `theme=None`, and `badges.lookup()` covers it. It's stored as a `BadgeOwned` row but is NOT one of the 24: it isn't in `BADGES`, the badge case or the `n / 24` count. The tick comes from the Jinja global `is_verified(user)` (`avatars.bind_verified`: one query per page) through the `tick(u)` macro in `_macros.html`, used by `user_link`, `user_chip`, both profile headers, the DM thread header and the inbox. Fragments (account search) need `session=` passed to `render_fragment` for avatars and ticks.
- The -illion game does NOT reveal example answers after each prompt (too easy; user request).
- **Bonuses** (each with its own limit, outside the 150/day game cap; each is once-only through `CoinTx.ref`):
  - daily login: 10, paid in `render()`, cached in the session as `daily_paid`
  - first post of the day: 15, in `/submit`, shown as a toast via `session["coin_toast"]`
  - Reels: 1 per metre scrolled, max 30/day, tracked in `ReelBonus`, from the already-clamped `px` in `/reels/stats`
- Tests: `tests/conftest.py` turns the daily bonus off (it would change exact balances) unless a test is marked `@pytest.mark.daily_bonus`.

## Profile photos (`app/avatars.py`, `app/images.py`)
- **Flow:**
  1. Settings → upload (`photo.js` shrinks it to ≤1024px JPEG in the browser; Vercel's request limit is 4.5 MB).
  2. `POST /settings/photo` → `images.clean_upload` (Pillow: JPEG/PNG/WebP only, decompression-bomb guard, rotation applied, **all metadata dropped** by copying pixels into a fresh image, 512px square WebP).
  3. The original is saved to the **private** R2 bucket at `orig/{uid}/{v}.webp`, and the uploader's current world is restyled at once.
  4. Every other world is restyled **lazily on a profile view** in that world (`avatars.heal`, 8s). List pages, chips and bylines never generate; they only show what exists.
- **Restyling:** Workers AI **FLUX.2 [klein] 4B** with the photo as `input_image_0` (multipart; references ≤512px), falling back to SD 1.5 img2img (strength 0.55). Prompts come from `THEMES[...]["portrait_style"]` plus likeness and safe-for-work wording (`avatars.prompt_for`). World images go to the **public** bucket at `w/{uid}/{v}/{theme}.webp`; the paths are versioned, so caching is immutable.
- **Limits:** `images.daily_budget()` = **45** restyles a day site-wide (`ApiUsage` `cfimg:{date}`). This was **measured 2026-11-29**: a 512px klein portrait costs ~200 neurons, so the free 10k/day covers ~49. Override it with the `CF_IMAGE_DAILY_BUDGET` env var and 3 uploads per user per day (`photo:{uid}:{date}`). Replacing a photo bumps the version and deletes the old objects; Remove deletes everything.
- **R2 without boto3:** `images._sign` does AWS SigV4 (region `auto`) with stdlib hmac, and httpx sends PUT/GET/DELETE.
- **Display:** templates call the Jinja global `avatar_url(user)`. `avatars.bind(session, theme)` runs in `render()` and loads one `{uid: url}` map per page lazily. It's used in `user_link` (bylines), `user_chip`, the profile header (with a "Painting this world's portrait…" placeholder) and Settings.
- **Allowance used up:** `render()` sets `paint_paused` (configured and `budget_left` false). Profile and post placeholders then say "Today's painting allowance is used up. Back after midnight UTC" instead of "Painting…", and an upload returns `photo=paused`.
- Env: `CF_ACCOUNT_ID`, `CF_AI_TOKEN`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_PUBLIC`, `R2_BUCKET_PRIVATE`, `R2_PUBLIC_URL`. Without them the section hides itself and `/healthz` reports `images_configured: false`. Tests (`tests/test_photos.py`) mock `images.put/get/delete/restyle`, so never hit Cloudflare in tests.

## Post images (`app/postimages.py`)
- **Pipeline:** `/submit` takes an optional `image` (multipart; `photo.js` shrinks it and sends the WHOLE form). The image is validated BEFORE the post is created (`check_upload`), so a bad image never leaves a half-made post. `images.clean_upload(square=False)` keeps the aspect ratio (longest side 512, multiples of 16) and strips metadata. Same buckets, model and **shared daily budget** as profile photos.
- **Storage:** the original goes to the PRIVATE bucket at `post/{id}/orig.webp`; only the author can view it, via `GET /p/{id}/image/original`, an author-only proxy. Repaints go to the PUBLIC bucket at `post/{id}/{theme}.webp`.
- **Repainting:** the author's world is done at submit time; other worlds on the first post-page view in that world (`postimages.heal`). That gets the time left from a 12s page budget after the text heal, and is skipped if less than 3s remain. Feed rows only show a thumbnail once their world's repaint exists. Prompts use `THEMES[...]["scene_style"]` plus the post title, keeping the composition and turning things into in-world equivalents, safe for work, no text.
- **Reports and limits:** `POST /p/{id}/image/report` (any logged-in non-author) hides the image for everyone at once and stops any more repaints. 5 image posts per user per day (`postimg:{uid}:{date}`). Deleting a post deletes its images.

## Friends (`app/friends.py`)
- `Friendship` table: one row per pair (`user_a_id < user_b_id`), with `requester_id` and status `pending|accepted`. Requesting someone who already asked you auto-accepts. Decline, cancel and remove all delete the row.
- Routes are POST `/friends/request|accept|decline|remove/{name}` with a `next` field (checked by `safe_next`: same-site paths only). Removing requires the GET `/friends/remove/{name}` "Are you sure?" page first. `/friends` is the full page (used on mobile).
- **Account search:** a box between Friends and Suggested Friends. `friends.search_users` returns the top **8** (`SEARCH_K`) case-insensitive username matches: exact first, then prefix matches, then contains, shorter names first, never yourself, `%`/`_` escaped. app.js fetches `GET /users/search?q=&next=` (200ms debounce; returns `{html}` rendered from `_user_results.html` with the right friend button per result). Without JS the form falls back to `/friends?q=`.
- Suggestions: people you've DMed (most recent first), then people in your world, excluding friends/pending/you. Each shows their world.
- "Friends" / "Suggested Friends" and the friend buttons are plain English in every world (user request).
- **Layout:** at ≥1100px `.layout` is a symmetric 3-column grid (300px | feed | 300px), so the feed is exactly centred. The right column is `.friends-panel`, rendered from `render()`'s `friends_panel` data. Below 1100px the panel is hidden, and Friends is a chip in the Activities row (after Messages) and in the ☰ menu, with a badge for pending requests.

## Pokes (`app/pokes.py`, `/pokes`)
- Facebook-style pokes, **friends only**. There's one `Poke` row per pair (`user_a_id < user_b_id`) holding `last_poker_id` and `count`, the running total both ways. You can poke if nobody has poked yet or the OTHER person poked last; then it's their turn (`msg=wait` otherwise).
- `/pokes` has three sections: **Poked you** (Poke back), **Waiting for them to poke back**, and **Not poked yet**, each with the count. `POST /pokes/{name}` takes `next` (checked by `safe_next`), and there's a Poke / Poke back button on friends' profiles.
- The sidebar entry "Pokes" (plain English, logged-in only, under Friends) has a badge of `pokes_pending` (one query in `render()`): pokes waiting for YOU.

## Routes
`/register` `/login` `/logout` `/settings` (theme switch + bio form → `POST /settings/bio`), `/u/{name}` (profile), `/u/{name}/stats` (stats tab), `POST /reels/stats`, `POST /settings/wallet`, `POST /coins/bridge`, `/friends` (+`POST /friends/request|accept|decline|remove/{name}`), `/messages` (inbox), `/messages/{id}` (thread; `/poll`, `?before=` for older), `/messages/with/{name}`, `/messages/unread`, `/reels` (+`/reels/more`, `/reels/{id}/report`), `/words` (+`POST /words/guess`, `POST /words/new`), `/illion` (+`POST /illion/answer`, `POST /illion/new`), `/shop` (+`POST /shop/buy/{id}`), `/search?q=`, `/notifications`, `/pokes` (+`POST /pokes/{name}`), `/p/{id}/edit|delete`, `/c/{id}/edit|delete`, `/` (feed, `?sort=hot|new|top`), `/submit`, `/p/{id}`, `/p/{id}/comment` (form field `parent_id` for replies), `/p/{id}/retry`, `/c/{id}/retry`, `GET /healthz` (DB kind and model chain, no secrets), `POST /vote` (JSON `{type: post|comment, id, value: 1|-1}`; repeating the same vote clears it).

## Env vars (`.env`, see `.env.example`)
`LLM_API_KEY`, `LLM_BASE_URL` (default Groq), `LLM_MODEL`, `LLM_FALLBACK_MODELS`, `GEMINI_API_KEY`, `SECRET_KEY`, `DATABASE_URL`. `VERCEL=1` is set automatically on Vercel; it turns on secure cookies and, with no DB URL, an ephemeral `/tmp` SQLite.

## Run / test
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env          # add a Groq key
uvicorn app.main:app --reload   # http://127.0.0.1:8000
pytest -q                       # LIVE_LLM_KEY=<key> pytest -s -k live  to try the real LLM
```

## Theme look & UI words
- Each world's look is a block in `app/static/skins.css` scoped by `body[data-theme="<key>"]`. It overrides the CSS variables in `style.css` (colours, `--font-*`, `--radius`, `--topbar-*`, `--tip-*`) and paints `.backdrop`, a fixed full-screen element. Don't use `background-attachment: fixed`, because it breaks on iOS. Worlds use fixed palettes and ignore OS dark mode.
- **Plain-English navigation:** `PLAIN_KEYS` in `ui_strings.py` (Feed, Reels, Messages, Log in, Join, Log out, Username, Password, + New post, My/Edit Profile, Hot/New/Top) are the same in every world, at the user's request, so core navigation is instantly recognisable. Don't re-theme them; everything else stays themed. Activities panel order: Feed, Messages, then the activities.
- UI words: never hard-code English in templates. Use `{{ ui('key') }}`, which renders the themed word in `<span class="ui" data-en="English">`. Use `{{ ui_text('key') }}` for attributes like placeholder/title, and `{{ ui_count(n) }}` for "3 comments". Every key in `UI_EN` must exist for every theme (a test enforces this). Desktop shows the English on hover (CSS `::after`, only on `hover: hover` devices). Phones show it on a **long-press** (app.js), which suppresses the click that follows.
- **Tab icons:** `static/favicons/<theme>.png` (64px) and `-180.png` (apple-touch). base.html links the viewer's world. Regenerate with `scripts/make_favicons.py` (dev-only Pillow + Windows emoji font, single-codepoint emoji only). `/favicon.ico` serves the default world's icon.
- **Adding a world** = a favicon entry in `scripts/make_favicons.py` + a `THEMES` entry (name, emoji, style, fonts) + a `UI[theme]` dict + a `skins.css` block + a preview swatch in style.css (`.theme-option[data-preview=…]`).
- **Phones (≤560px):** nav collapses to "+ New post" plus a ☰ menu (`.desktop-only` / `.mobile-only`), Hot/New/Top become 3 equal tabs, and the picker is one column. Per-world phone font sizes live in the `📱 PHONES` block at the end of skins.css. Use `.nw` (nowrap) for phrases that must not split, like "3 hollers" or "by name". Check 360px and 390px for horizontal overflow after layout changes.
- **Self-healing translations (`app/lazy.py`):** viewing a post page fills in the viewer's world if it's missing: the post (one call), then all its missing comments in ONE batched call (`llm.translate_comments_batch`, up to 25). Viewing a profile does the same for the bio. The page shares a 9s LLM budget (`llm.budget_cap` contextvar) so it stays inside the host time limit; leftovers heal on a later view. Lazy failures are logged and never mark an item `failed`. Concurrent heals of the same item are fine (IntegrityError is swallowed). Result: new worlds and transient failures fix themselves as people read. Feed titles show the original until the post has been opened once in that world.
- Optional bulk backfill (e.g. to make the feed fully themed right after adding a world): `python scripts/backfill.py --theme <key>` with `DATABASE_URL` set to the Neon URL. DMs backfill themselves when opened.
- Screenshot every world after visual changes: Playwright is a dev-only tool here (installed in .venv, not in requirements.txt).

## Conventions
- **Every third-party import must be in `requirements.txt`.** Vercel installs only that file. The local .venv also has dev tools (pytest, httpx, playwright, pillow), so a missing requirement works locally but crashes production on import (every page 500s `FUNCTION_INVOCATION_FAILED`). This happened once with `httpx` in app/reels.py. `test_every_third_party_import_is_in_requirements` guards it. When adding an import, add the package and its entry in that test's map.
- At ≥1000px the top bar never wraps: the search box shrinks first (min-width 0), then a long username truncates. Below that it wraps (tablets/phones). Re-check 1100/1280px after adding anything to the top bar: an un-shrinkable item there once pushed the icons onto a second row.
- Friend rows (`.fp-list li` with a ✉, `.friend-grid`) never wrap: a long name truncates with an ellipsis (`title` shows it in full). Check with 20+ character usernames after changing the panels.
- Desktop layout is a CSS grid (`.layout`). Grid items with `margin: auto` shrink-to-fit, which is why `.layout > .container` has `width: 100%`. Check desktop screenshots with *long* content after layout changes.
- After every deploy, check `/healthz` returns 200 (it also reports `startup_error` if database setup fails).
- Keep the basic loop working at all times (sign up, post, see it rewritten, comment, vote). It's a hackathon, so demo-ability wins.
- New features go on the EXTENSIONS.md list first and are ticked off there when done.
- Keep the LLM provider-agnostic (OpenAI-compatible API only) and keep one call per item.
- Escape all user and LLM text (Jinja autoescape). Never mark LLM output `|safe`.
