# LARPiverse: extensions / roadmap

The original brief was text posts, login, comments, votes and rewriting into every world. Everything else here was added on top. New ideas go on this list first and are ticked off when done. See CLAUDE.md for how each built feature works.

## Built (CamHack 2026, 28–29 Nov)

### Worlds and rewriting
- [x] Six worlds, each with its own skin, fonts, background painting, themed UI words (English on hover or long-press), browser-tab icon and currency. 💘 Rom-Com was added as the sixth (flirty, cheesy, PG).
- [x] Plain-English core navigation in every world (Feed, Messages, Friends, Pokes, Log in, + New post, …).
- [x] Self-healing translations: posts, comments, bios, DM threads and inbox previews fill in the viewer's missing world when viewed. Plus a bulk `scripts/backfill.py --theme <key>`.
- [x] LLM fallback chain (Groq models → Gemini) with a shared time budget; URLs shielded from the LLM.

### Social
- [x] Profiles with a themed bio, stats, recent posts, badge case and friends list.
- [x] Link posts (title links out, `↗ domain`); clickable URLs in posts, comments and bios.
- [x] DMs: inbox, unread badges, read receipts, live updates by polling, rewritten into both people's worlds, rate-limited.
- [x] Friends: requests, accept/decline/cancel, remove with confirmation, right-hand panel, suggestions, account search (top 8 as you type).
- [x] Pokes (Facebook-style, friends only, poke back before poking again, running counts, sidebar badge).
- [x] Edit and delete posts and comments, Reddit-style (no title edits, 3-minute grace, locked after 6 months, "[deleted]" keeps replies).
- [x] Notifications (🔔 in the top bar): replies, friend requests, accepted requests and pokes.
- [x] Post search (original text + your world's version).
- [x] Comment sorting (Top / New).

### Pictures
- [x] Profile photos repainted per world (Cloudflare Workers AI FLUX.2 klein + R2; lazy per world; metadata stripped; private originals).
- [x] Image posts repainted per world (keeps the shape; author-only originals; report-to-hide).
- [x] Daily image budget measured at about 200 neurons per image (45 a day by default, `CF_IMAGE_DAILY_BUDGET`).

### Activities
- [x] Reels: endless world-themed YouTube Shorts with in-world captions, a shared pool and a quota guard.
- [x] Word game (Piratle, Spacele, Teacuple, Dragonle, Rockle, Crushle), with streaks and stats.
- [x] -illion rarity game (Piratillion, Spacillion, …): curated lists, AI judge, crowd rarity, "No echo" retries, world mascot track.
- [x] Stats tab: Reels, both games and the treasury, with an All worlds / per-world filter using each world's game names.

### $LARPIV
- [x] In-app coin from game wins plus daily login, first post of the day and Reels bonuses, each capped.
- [x] Paid "Verified" blue tick (the joke), sold in every world's shop, shown next to your name everywhere.
- [x] Shop + badge case: 24 unique badges (4 per world, game-icons.net art), collected across worlds.
- [x] Treasury labelled in the world where each coin was earned or spent.
- [x] Testnet mirror: ERC-20 on Base Sepolia, wallet linking, send any amount (testnet only, no real value).

## Next up (most valuable first)
- [ ] **Block & report users** (DMs, pokes, friend requests). The most important gap for a public site.
- [ ] **Automatic image safety check** before repainting, and a review queue for reported images (currently one report hides an image).
- [ ] **CSRF tokens** on forms (right now only SameSite=Lax cookies protect them).
- [ ] **Theme feed titles too:** one batched call for the visible posts missing the viewer's world. They currently show the original until opened once.
- [ ] **Alembic migrations:** new features currently have to use new tables, because `create_all` never adds columns.

## Ideas
- **Worlds:** more preset worlds (Noir detective, Wild West, Cyberpunk, Ancient Rome, Shakespearean, Superhero, Post-apocalyptic); see CLAUDE.md "Adding a world". Usernames shown in each world (a stable LLM-generated alias per user per world).
- **Social:** subforums named per world ("crews", "guilds", "tribes"); a friends-only feed filter; "people you may know" via mutual friends; Stories that expire after 24 h; link previews (Open Graph, fetched server-side with SSRF protection).
- **DMs:** unsend/delete, typing indicator, group chats, reactions, message search; real-time via a hosted pub/sub (Pusher/Ably) instead of polling.
- **Games:** daily shared puzzles with leaderboards for both games; a "translate this" game (guess the original sentence from its pirate or caveman version); world-vs-world leaderboards; a collaborative story; more -illion prompts and "X% of players said this".
- **Shop:** profile flair or name colours, a badge shown next to your name in the feed, limited-edition badges, gifting badges to friends, tipping posts.
- **Pictures:** a portrait gallery on profiles showing all six worlds side by side; regenerating a world you don't like (with a daily limit).
- **Reels:** a hand-curated "always include" list per world, likes, "more like this".
- **Scale:** queue rewrites and repaints (e.g. QStash) instead of doing them during the request; cache LLM output.

## Not planned
- A real-value cryptocurrency. See CLAUDE.md "Coins" for why (UK FCA rules, farming, custody).
