"""Image plumbing: Cloudflare R2 storage + Cloudflare Workers AI restyling, with a daily budget.

- R2 speaks the S3 API. We only need PUT/GET/DELETE, so requests are signed here with AWS
  Signature V4 (stdlib hmac/hashlib) and sent with httpx, instead of pulling in boto3 (~90 MB).
  Two buckets: R2_BUCKET_PUBLIC (world images, served from R2_PUBLIC_URL) and R2_BUCKET_PRIVATE
  (uploaded originals, never public; read back only to make more world versions).
- Restyling uses FLUX.2 [klein] 4B, which takes a reference image (input_image_0, <=512px), so the
  result keeps the person's likeness. Fallback: SD 1.5 img2img. Both are on Workers AI's free tier
  (10,000 neurons/day shared; ~200 per portrait), so every generation is counted against
  daily_budget() (ApiUsage).
- Tests monkeypatch put/get/delete/restyle: never hit the network in tests.
"""

import base64
import datetime as dt
import hashlib
import hmac
import io
import logging
import os
import time
from urllib.parse import quote

import httpx
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from .db import ApiUsage

log = logging.getLogger("larpiverse.images")

# Measured 2026-11-29: one 512px FLUX.2 klein portrait ~= 200 neurons (7 images used 1.42k), so the
# free 10,000/day covers ~49. Default 45 leaves a margin; override with CF_IMAGE_DAILY_BUDGET (e.g.
# higher on the Workers Paid plan, where extra neurons are $0.011 per 1,000).
NEURONS_PER_IMAGE = 200
DEFAULT_DAILY_BUDGET = 45


def daily_budget() -> int:
    try:
        return max(0, int(os.getenv("CF_IMAGE_DAILY_BUDGET", DEFAULT_DAILY_BUDGET)))
    except ValueError:
        return DEFAULT_DAILY_BUDGET
KLEIN = "@cf/black-forest-labs/flux-2-klein-4b"
SD_IMG2IMG = "@cf/runwayml/stable-diffusion-v1-5-img2img"
SIZE = 512                    # stored + reference image size (klein references must be <=512px)


class ImageError(Exception):
    pass


def configured() -> bool:
    return all(os.getenv(k) for k in ("CF_ACCOUNT_ID", "CF_AI_TOKEN", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
                                      "R2_BUCKET_PUBLIC", "R2_BUCKET_PRIVATE", "R2_PUBLIC_URL"))


def bucket_public() -> str:
    return os.environ["R2_BUCKET_PUBLIC"]


def bucket_private() -> str:
    return os.environ["R2_BUCKET_PRIVATE"]


def public_url(key: str) -> str:
    return os.getenv("R2_PUBLIC_URL", "").rstrip("/") + "/" + key


# ---------------------------------------------------------------- daily budget

def _budget_key() -> str:
    return "cfimg:" + dt.datetime.now(dt.timezone.utc).date().isoformat()


def used_today(session: Session) -> int:
    row = session.get(ApiUsage, _budget_key())
    return row.units if row else 0


def budget_left(session: Session) -> bool:
    return used_today(session) < daily_budget()


def spend(session: Session, n: int = 1) -> None:
    key = _budget_key()
    row = session.get(ApiUsage, key) or ApiUsage(key=key, units=0)
    row.units += n
    session.add(row)
    try:
        session.commit()
    except IntegrityError:  # first spend of the day raced another request
        session.rollback()
        row = session.get(ApiUsage, key)
        row.units += n
        session.add(row)
        session.commit()


# ---------------------------------------------------------------- R2 (S3 API, SigV4)

def _sign(method: str, bucket: str, key: str, body: bytes, content_type: str = "") -> tuple[str, dict]:
    account = os.environ["CF_ACCOUNT_ID"]
    host = f"{account}.r2.cloudflarestorage.com"
    path = f"/{bucket}/{quote(key, safe='/')}"
    now = dt.datetime.now(dt.timezone.utc)
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(body).hexdigest()
    headers = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    if content_type:
        headers["content-type"] = content_type
    signed = ";".join(sorted(headers))
    canonical = "\n".join([method, path, "", "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, payload_hash])
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])

    def h(k: bytes, msg: str) -> bytes:
        return hmac.new(k, msg.encode(), hashlib.sha256).digest()

    k = h(h(h(h(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode(), day), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
                                f"SignedHeaders={signed}, Signature={sig}")
    return f"https://{host}{path}", headers


def put(bucket: str, key: str, data: bytes, content_type: str = "image/webp") -> None:
    url, headers = _sign("PUT", bucket, key, data, content_type)
    headers["cache-control"] = "public, max-age=31536000, immutable"  # keys are versioned
    r = httpx.put(url, content=data, headers=headers, timeout=15)
    if r.status_code >= 300:
        raise ImageError(f"R2 PUT {key}: {r.status_code} {r.text[:200]}")


def get(bucket: str, key: str) -> bytes:
    url, headers = _sign("GET", bucket, key, b"")
    r = httpx.get(url, headers=headers, timeout=15)
    if r.status_code >= 300:
        raise ImageError(f"R2 GET {key}: {r.status_code}")
    return r.content


def delete(bucket: str, key: str) -> None:
    url, headers = _sign("DELETE", bucket, key, b"")
    r = httpx.delete(url, headers=headers, timeout=15)
    if r.status_code >= 300 and r.status_code != 404:
        log.warning("R2 DELETE %s: %s", key, r.status_code)


# ---------------------------------------------------------------- image processing (Pillow)

MAX_UPLOAD = 4 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _fit_box(w: int, h: int, side: int = SIZE) -> tuple[int, int]:
    """Keep the aspect ratio, longest side = `side`, both sides multiples of 16 (model-friendly)."""
    scale = side / max(w, h)
    return max(64, round(w * scale / 16) * 16), max(64, round(h * scale / 16) * 16)


def clean_upload(raw: bytes, square: bool = True) -> bytes:
    """Validate an uploaded image and return a WebP with NO metadata (EXIF/GPS dropped: only pixels
    are copied into a fresh image): SIZE x SIZE if `square` (profile photos), else the original
    aspect ratio with the longest side SIZE (post images). Raises ImageError on anything that isn't
    a real JPEG/PNG/WebP image."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not raw or len(raw) > MAX_UPLOAD:
        raise ImageError("too_big" if raw else "empty")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ALLOWED_FORMATS:
                raise ImageError("bad_type")
            if im.width * im.height > 40_000_000:  # decompression-bomb guard
                raise ImageError("too_big")
            im = ImageOps.exif_transpose(im)  # honour the phone's rotation before dropping EXIF
            box = (SIZE, SIZE) if square else _fit_box(im.width, im.height)
            im = ImageOps.fit(im.convert("RGB"), box, Image.LANCZOS)
            clean = Image.new("RGB", im.size)
            clean.paste(im)
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise ImageError("bad_type") from e
    return to_webp(clean)


def to_webp(im, quality: int = 82) -> bytes:
    out = io.BytesIO()
    im.save(out, "WEBP", quality=quality, method=4)
    return out.getvalue()


def _normalise(img_bytes: bytes, size: tuple[int, int]) -> bytes:
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(img_bytes)) as im:
        return to_webp(ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS))


def dimensions(webp: bytes) -> tuple[int, int]:
    from PIL import Image
    with Image.open(io.BytesIO(webp)) as im:
        return im.size


# ---------------------------------------------------------------- Workers AI restyle

def _ai_url(model: str) -> str:
    return f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/{model}"


def restyle(original_webp: bytes, prompt: str, timeout: float = 20.0) -> bytes:
    """Return a WebP of `original_webp` restyled per `prompt`, at the original's size (<= SIZE)."""
    from PIL import Image
    headers = {"Authorization": f"Bearer {os.environ['CF_AI_TOKEN']}"}
    png = io.BytesIO()
    with Image.open(io.BytesIO(original_webp)) as src:
        size = src.size
        src.convert("RGB").save(png, "PNG")
    png = png.getvalue()
    deadline = time.monotonic() + timeout
    errors = []
    try:  # 1) FLUX.2 klein with the photo as a reference image
        r = httpx.post(_ai_url(KLEIN), headers=headers, timeout=max(3.0, deadline - time.monotonic()),
                       data={"prompt": prompt, "width": str(size[0]), "height": str(size[1])},
                       files={"input_image_0": ("photo.png", png, "image/png")})
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json"):
            b64 = (r.json().get("result") or {}).get("image")
            if b64:
                return _normalise(base64.b64decode(b64), size)
        elif r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
            return _normalise(r.content, size)
        errors.append(f"klein {r.status_code}: {r.text[:200]}")
    except httpx.HTTPError as e:
        errors.append(f"klein: {e}")
    if deadline - time.monotonic() > 4:
        try:  # 2) SD 1.5 img2img fallback (weaker likeness, but usually available)
            r = httpx.post(_ai_url(SD_IMG2IMG), headers=headers, timeout=max(3.0, deadline - time.monotonic()),
                           json={"prompt": prompt, "image_b64": base64.b64encode(png).decode(),
                                 "strength": 0.55, "num_steps": 20})
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                return _normalise(r.content, size)
            errors.append(f"sd {r.status_code}: {r.text[:200]}")
        except httpx.HTTPError as e:
            errors.append(f"sd: {e}")
    raise ImageError("restyle failed: " + " | ".join(errors))
