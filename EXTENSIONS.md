# LARPiverse: extensions / polish backlog

These are on top of the basic version (text posts, login, comments, votes, theme rewriting). Tick them off as they're done.

## Planned (from the original brief)
- [x] **A different look for each theme.** Done 2026-11-28: `app/static/skins.css` (CSS skins on `body[data-theme]`), themed UI words with English on hover or long-press (`app/ui_strings.py`), and public-domain background paintings (see CREDITS.md). Possible extras: cave paintings in the Caveman background, sound effects, an animated quill or typewriter while posting.
- [ ] **Image posts with an in-theme version of each image.** Upload an image, then make a version per theme with image-to-image or image generation (caption → themed prompt). The text model can write the themed prompt using the post text as context. Images need storage (e.g. Vercel Blob). Consider cost and rate limits.
- [x] **User profiles + themed bio.** Done 2026-11-28: `/u/<name>` shows the bio rewritten into the viewer's world, plus stats (posts, comments, reputation) and recent posts. Edit the bio in Settings (max 300 chars). Groundwork for DMs.
- [x] **Link posts.** Done 2026-11-28: posts can carry a URL (title links out, `↗ domain`), and URLs in posts, comments and bios are clickable. URLs are shielded from the LLM so they're never 'themed'.
- [ ] **Link previews.** Fetch the page's title, description and image (Open Graph) when a link is posted, show a themed preview card, and maybe let the LLM theme the *preview text* (never the URL). Fetch server-side with a timeout, size limit and private-IP blocking (SSRF).
- [ ] **Profile pictures, re-themed per world.** Upload an avatar, then make a per-world version with image-to-image (e.g. a pirate portrait, an oil-painted Victorian likeness, a cave painting, a sci-fi ID hologram). Needs storage (e.g. Vercel Blob), a `ProfilePicture` table (original + per-theme URLs) and a fallback (a themed silhouette or initials) when generation fails. Shares cost and rate-limit concerns with image posts.
- [x] **DMs.** Done 2026-11-28: inbox (top-bar icon + unread badge), threads with read receipts, live updates by polling, Message button on profiles. Each message is rewritten into both people's worlds, with chat history as context.
- [ ] **DM extras:** unsend/delete messages, **block & report** users (important once the site is public), typing indicator, group chats, message search, reactions.
- [ ] **Real-time without polling:** a hosted pub/sub (e.g. Pusher/Ably free tier) or Vercel-compatible SSE, for instant delivery and typing indicators, plus push/email notifications for new messages.
- [ ] **Stories.** Short posts that expire after 24h, rewritten the same way.
- [x] **💘 Rom-Com world** added 2026-11-28 (sixth world: flirty, cheesy, PG).
- [ ] **More preset themes** (not custom ones): e.g. Noir detective, Wild West, Cyberpunk, Ancient Rome, Shakespearean, Superhero, Post-apocalyptic. Each one needs a `THEMES` entry, a `UI` word list and a `skins.css` skin (see CLAUDE.md "Adding a world"). Old posts need their missing themes filled in (see the backfill item below).

## Activities panel (left sidebar)
- [x] **Reels**: endless world-themed YouTube Shorts with in-world captions (needs `YOUTUBE_API_KEY`).
- [ ] Reels: a hand-curated 'always include' list per world, likes, and 'more like this'.
- [x] **Word game** (Wordle-style mechanics, themed per world: Rockle, Piratle, Spacele, Teacuple, Dragonle, Crushle). 4–7 letter themed answers, any real English word as a guess, unlimited rounds. Every round is stored in `WordGame`.
- [x] **Word game streaks:** current and best win streak per world (consecutive won rounds), shown at the end of each round.
- [x] **Word game stats:** number of games played and won, win %, and guess distribution (1–6). All derivable from `WordGame` history, which is already recorded.
- [x] **Reels stats:** record distance scrolled / number of reels watched per user (count slides activated in reels.js, batch them to the server), and show them on profiles ("Reels watched: 214").
  Done 2026-11-28: a profile **Stats tab** (`/u/<name>/stats`) shows reels watched and distance scrolled, plus rounds completed, win %, current and best streak, and the guess distribution. The streak also shows at the end of each round.
- [ ] Stats ideas: per-world breakdowns, a site-wide leaderboard (longest streak, most metres scrolled), badges/achievements ('Scrolled a kilometre', '10-win streak').
- [x] **-illion rarity game** (Krillion-style: Rockillion, Piratillion, Spacillion, Teacupillion, Dragonillion, Crushillion). 7 themed prompts × 25s, rarer correct answers score more; curated lists + AI judge for unlisted answers + crowd frequency; per-world mascot track; Stats card and coins.
- [x] **Profile photos repainted per world** (Cloudflare Workers AI FLUX.2 klein + R2; lazy per world, daily budget).
- [x] Image uploads in posts, repainted per world (report-to-hide; originals only visible to the author).
- [ ] Stronger image moderation: an automatic safety check before repainting, and a review queue for reported images.
- [x] **Pokes** (Facebook-style, friends only, poke back before poking again, running counts).
- [x] **Shop + badge case:** 4 themed badges per world (game-icons.net art), bought with $LARPIV and shown on profiles. Bonuses: daily login (10), first post of the day (15), Reels at 1 coin per metre (max 30/day).
- [ ] Shop extras: profile themes/flair, a badge shown next to your name in the feed, limited-edition badges, gifting badges to friends.
- [ ] -illion extras: more prompts per world, a daily shared round with a leaderboard, players suggesting prompts, showing "X% of players said this".
- [ ] Word game extras: hard mode (revealed hints must be reused), a daily shared puzzle per world with a leaderboard, and a themed definition or in-world LLM fact after each round.
- [ ] Games ideas: a daily in-world riddle/quiz (LLM-generated per world), a 'translate this' guessing game (guess the original sentence from its pirate/caveman version), world-vs-world leaderboards, a collaborative story where each post continues the last.

## $LARPIV coin
- [x] In-app coin earned from word-game wins (themed per world, daily cap, Treasury on the Stats tab).
- [x] Testnet mirror: ERC-20 on Base Sepolia, wallet linking and "bridge" minting (testnet only, no real value).
- [ ] Spend coins: profile flair/badges, custom name colours, unlocking an extra world early, tipping posts.
- [ ] Earn from other activities (a daily login bonus, first post of the day, reels milestones), each with its own cap.
- [ ] Leaderboard (richest players per world).
- [ ] NOT planned: a real-value token. See CLAUDE.md "Coins" for why (UK FCA rules, farming, custody).

## Friends
- [x] Friend requests (accept/decline/cancel), remove with confirmation, friends list on profiles, right-hand Friends panel with suggestions (DM partners, same world).
- [ ] Friends-only feed filter, notifications for new requests, "people you may know" via mutual friends, block list (pairs with DM blocking).

## Other ideas
- [x] Self-healing translations: posts, comments and bios fill in the viewer's missing world when viewed (`app/lazy.py`).
- [ ] Heal feed titles too: one batched call for the visible posts missing the viewer's world (they currently show the original until opened once).
- [x] Backfill job: `scripts/backfill.py --theme <key>` rewrites existing posts, comments and bios into a newly added world, in batches with a sleep for rate limits. (A Vercel Cron version could run it automatically.)
- [ ] Subforums ("guilds" / "crews" / "tribes"), named in each theme.
- [ ] Usernames shown in each theme (a stable, LLM-generated alias per user per theme).
- [x] Notifications for replies (🔔 in the top bar).
- [x] Editing and deleting posts and comments (re-runs the rewrite on edit; Reddit-style: no title edits, 3-min grace, locks after 6 months).
- [x] Post search (original text + your world's version).
- [ ] Moderation: a content filter before rewriting, and reporting.
- [ ] Rate limiting per user, plus caching or queueing LLM calls. Fall back to a second provider (e.g. Gemini) when Groq returns 429.
- [ ] Streaming or async rewriting with optimistic UI (needs a queue on Vercel, e.g. QStash).
- [ ] Alembic migrations once the schema settles.
- [ ] CSRF tokens on forms (right now only SameSite=Lax cookies protect them).
