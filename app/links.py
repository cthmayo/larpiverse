"""Links: validating link-post URLs, turning URLs in text into safe <a> tags, and shielding
URLs from the LLM (it must never 'theme' a URL, e.g. github.com -> githarrr.com)."""

import re
from urllib.parse import urlsplit

from markupsafe import Markup, escape

MAX_URL = 2000

# A URL in running text: http(s)://… up to whitespace or <>"; trailing punctuation is trimmed below.
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
TRAILING = ".,;:!?)]}'\""
TOKEN_RE = re.compile(r"⟦URL(\d+)⟧")

LINK_ATTRS = 'target="_blank" rel="noopener noreferrer nofollow ugc"'


def normalize_url(raw: str) -> str | None:
    """Return a clean http(s) URL, or None if it isn't a safe, plausible web link.
    'example.com/x' is accepted and becomes 'https://example.com/x'."""
    url = (raw or "").strip()
    if not url:
        return None
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.IGNORECASE):
        if ":" in url.split("/")[0] and not re.match(r"^[^:/]+:\d+(/|$)", url):
            return None  # some other scheme such as javascript: or mailto: -> refuse
        url = "https://" + url
    if len(url) > MAX_URL or any(c.isspace() for c in url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname or "." not in parts.hostname:
        return None
    return url


def domain(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _split_trailing(url: str) -> tuple[str, str]:
    """'https://x.com/a).' -> ('https://x.com/a', ').'), keeping a ')' that balances a '(' in the URL."""
    tail = ""
    while url and url[-1] in TRAILING:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        tail = url[-1] + tail
        url = url[:-1]
    return url, tail


def linkify(text: str | None) -> Markup:
    """Escape text and turn http(s) URLs into safe external links."""
    if not text:
        return Markup("")
    out, pos = [], 0
    for m in URL_RE.finditer(text):
        url, tail = _split_trailing(m.group(0))
        out.append(escape(text[pos:m.start()]))
        if normalize_url(url):
            out.append(Markup(f'<a class="ext-link" href="{{}}" {LINK_ATTRS}>{{}}</a>').format(url, url))
        else:
            out.append(escape(url))
        out.append(escape(tail))
        pos = m.end()
    out.append(escape(text[pos:]))
    return Markup("").join(out)


def protect(*texts: str) -> tuple[list[str], list[str]]:
    """Replace every URL in the given texts with ⟦URLn⟧ tokens (numbered across all texts)."""
    urls: list[str] = []

    def sub(m: re.Match) -> str:
        url, tail = _split_trailing(m.group(0))
        urls.append(url)
        return f"⟦URL{len(urls)}⟧{tail}"

    return [URL_RE.sub(sub, t or "") for t in texts], urls


def restore(text: str, urls: list[str]) -> str:
    """Put URLs back in place of their ⟦URLn⟧ tokens (unknown tokens are dropped)."""
    if not urls:
        return text

    def sub(m: re.Match) -> str:
        i = int(m.group(1))
        return urls[i - 1] if 1 <= i <= len(urls) else ""

    return TOKEN_RE.sub(sub, text)


def missing(urls: list[str], *texts: str) -> list[str]:
    """URLs that appear in none of the (restored) texts, i.e. the model dropped them."""
    joined = "\n".join(texts)
    return [u for u in dict.fromkeys(urls) if u not in joined]


def with_missing_appended(text: str, urls: list[str], *also: str) -> str:
    """Append any URL that the model dropped (checking `text` and `also`), so a link is never silently lost."""
    lost = missing(urls, text, *also)
    return (text + ("\n" if text else "") + " ".join(lost)) if lost else text
