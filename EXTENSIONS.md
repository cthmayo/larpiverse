# LARPiverse: extensions / polish backlog

These are on top of the basic version (text posts, login, comments, votes, theme rewriting). Tick them off as they're done.

## Planned (from the original brief)
- [x] **A different look for each theme.** Done 2026-11-28: `app/static/themes.css` (CSS skins on `body[data-theme]`), themed UI words with English on hover or long-press (`app/ui_strings.py`), and public-domain background paintings (see CREDITS.md). Possible extras: cave paintings in the Caveman background, sound effects, an animated quill or typewriter while posting.
- [ ] **Image posts with an in-theme version of each image.** Upload an image, then make a version per theme with image-to-image or image generation (caption → themed prompt). The text model can write the themed prompt using the post text as context. Images need storage (e.g. Vercel Blob). Consider cost and rate limits.
- [ ] **DMs.** Private messages between users, rewritten into each recipient's theme. For consistency, put recent messages from the conversation in the context.
- [ ] **Stories.** Short posts that expire after 24h, rewritten the same way.
- [ ] **More preset themes** (not custom ones): e.g. Noir detective, Wild West, Cyberpunk, Ancient Rome, Shakespearean, Superhero, Post-apocalyptic. Each one needs a `THEMES` entry, a `UI` word list and a `themes.css` skin (see CLAUDE.md "Adding a world"). Old posts need their missing themes filled in (see the backfill item below).

## Other ideas
- [ ] Backfill job: rewrite existing posts and comments for newly added themes (an admin command or a Vercel Cron that goes in batches to stay within rate limits).
- [ ] Subforums ("guilds" / "crews" / "tribes"), named in each theme.
- [ ] Usernames shown in each theme (a stable, LLM-generated alias per user per theme).
- [ ] Notifications for replies.
- [ ] Editing and deleting posts and comments (re-run the rewrite on edit).
- [ ] Moderation: a content filter before rewriting, and reporting.
- [ ] Rate limiting per user, plus caching or queueing LLM calls. Fall back to a second provider (e.g. Gemini) when Groq returns 429.
- [ ] Streaming or async rewriting with optimistic UI (needs a queue on Vercel, e.g. QStash).
- [ ] Alembic migrations once the schema settles.
- [ ] CSRF tokens on forms (right now only SameSite=Lax cookies protect them).
