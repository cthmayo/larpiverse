"""LLM rewriting of posts/comments into every theme.

One LLM call per item returns *all* themes as JSON (saves on free-tier rate limits).
Uses the OpenAI-compatible API, so any provider works by changing env vars:
  LLM_BASE_URL  (default: Groq)   LLM_MODEL   LLM_API_KEY
If LLM_API_KEY is unset, a stub is used so the app still runs offline.
"""

import json
import logging
import os

from .themes import THEMES

log = logging.getLogger("larpiverse.llm")

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are the translation engine of LARPiverse, a social network where every \
user lives in a different themed world. You rewrite user-written text into several themes.

Rules:
- Preserve the meaning, facts, opinions, intent, questions and tone (jokey stays jokey, angry stays angry).
- Keep roughly the same length. Do not add new events, claims or story beats.
- Transform names, places, objects, technology, brands and slang into in-world equivalents.
- Be consistent: if context (an earlier post or comment) already establishes in-world names \
or terms for that theme, reuse exactly those.
- Never mention that the text was translated, and never break character.
- Output ONLY a JSON object, with exactly the requested keys."""


class TranslationError(Exception):
    pass


def _theme_block(themes: list[str]) -> str:
    return "\n".join(f'- "{t}": {THEMES[t]["name"]}. {THEMES[t]["style"]}' for t in themes)


def _client():
    from openai import OpenAI  # imported lazily so tests/stub don't need network

    return OpenAI(
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL),
        timeout=25,
        max_retries=1,
    )


def _llm_enabled() -> bool:
    return bool(os.getenv("LLM_API_KEY"))


def _call_json(user_prompt: str) -> dict:
    resp = _client().chat.completions.create(
        model=os.getenv("LLM_MODEL", DEFAULT_MODEL),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.8,
    )
    content = resp.choices[0].message.content or ""
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise TranslationError(f"LLM returned invalid JSON: {content[:200]}") from e


def translate_post(title: str, body: str, themes: list[str] | None = None) -> dict[str, dict[str, str]]:
    """Return {theme: {"title": ..., "body": ...}} for each theme."""
    themes = themes or list(THEMES)
    if not _llm_enabled():
        return {t: {"title": f"[{THEMES[t]['name']}] {title}", "body": body} for t in themes}

    prompt = (
        "Rewrite this forum post into each of these themes:\n"
        f"{_theme_block(themes)}\n\n"
        f"POST TITLE:\n{title}\n\nPOST BODY:\n{body or '(empty)'}\n\n"
        'Respond with JSON: {"<theme_key>": {"title": "...", "body": "..."}, ...} '
        f"with keys exactly {themes}. If the body is empty, return an empty string for body."
    )
    try:
        data = _call_json(prompt)
    except TranslationError:
        raise
    except Exception as e:  # network / API / rate-limit errors
        raise TranslationError(str(e)) from e

    out: dict[str, dict[str, str]] = {}
    for t in themes:
        item = data.get(t)
        if not isinstance(item, dict) or not isinstance(item.get("title"), str):
            raise TranslationError(f"LLM output missing theme {t!r}")
        out[t] = {"title": item["title"].strip(), "body": str(item.get("body", "")).strip()}
    return out


def translate_comment(
    body: str,
    context: dict[str, dict[str, str]],
    themes: list[str] | None = None,
) -> dict[str, str]:
    """Return {theme: body}.

    `context[theme]` holds that theme's already-translated post ("post_title", "post_body")
    and optionally "parent" (the themed parent comment), so names stay consistent.
    """
    themes = themes or list(THEMES)
    if not _llm_enabled():
        return {t: f"[{THEMES[t]['name']}] {body}" for t in themes}

    ctx_lines = []
    for t in themes:
        c = context.get(t, {})
        ctx_lines.append(
            f'=== Context for "{t}" ===\n'
            f"Post title: {c.get('post_title', '')}\n"
            f"Post body: {c.get('post_body', '') or '(empty)'}\n"
            + (f"Replying to comment: {c['parent']}\n" if c.get("parent") else "")
        )
    prompt = (
        "Rewrite this comment into each of these themes:\n"
        f"{_theme_block(themes)}\n\n"
        "The comment was written on a post. Here is the post (and the comment being replied to, "
        "if any) as already rewritten in each theme. Reuse the in-world names and terms they "
        "establish so the thread stays consistent:\n\n"
        + "\n".join(ctx_lines)
        + f"\nORIGINAL COMMENT:\n{body}\n\n"
        'Respond with JSON: {"<theme_key>": "<rewritten comment>", ...} '
        f"with keys exactly {themes}."
    )
    try:
        data = _call_json(prompt)
    except TranslationError:
        raise
    except Exception as e:
        raise TranslationError(str(e)) from e

    out: dict[str, str] = {}
    for t in themes:
        val = data.get(t)
        if isinstance(val, dict):  # tolerate {"body": "..."}
            val = val.get("body")
        if not isinstance(val, str):
            raise TranslationError(f"LLM output missing theme {t!r}")
        out[t] = val.strip()
    return out
