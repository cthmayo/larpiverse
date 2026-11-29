"""World-restyled profile photos. R2 and Workers AI are mocked: never touch the network here."""
import io

import pytest
from PIL import Image
from sqlmodel import Session, select

from tests.test_basic import make_client
from app import avatars, images
from app.db import AvatarImage, AvatarSource, User, engine


@pytest.fixture
def cloud(monkeypatch):
    """Fake R2 (a dict) + fake restyle that records which worlds were painted."""
    store, calls = {}, []
    monkeypatch.setattr(images, "configured", lambda: True)
    monkeypatch.setenv("R2_BUCKET_PUBLIC", "pub")
    monkeypatch.setenv("R2_BUCKET_PRIVATE", "priv")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://img.example")
    monkeypatch.setattr(images, "put", lambda b, k, d, content_type="image/webp": store.__setitem__((b, k), d))
    monkeypatch.setattr(images, "get", lambda b, k: store[(b, k)])
    monkeypatch.setattr(images, "delete", lambda b, k: store.pop((b, k), None))

    def fake_restyle(original, prompt, timeout=20.0):
        calls.append(prompt)
        return original  # "restyled"
    monkeypatch.setattr(images, "restyle", fake_restyle)
    return {"store": store, "calls": calls}


def _photo(fmt="JPEG", size=(900, 600), gps=False) -> bytes:
    im = Image.new("RGB", size, (200, 120, 90))
    out = io.BytesIO()
    if gps:
        exif = Image.Exif()
        exif[0x8825] = {1: "N", 2: (52.0, 12.0, 0.0), 3: "E", 4: (0.0, 7.0, 0.0)}  # GPS IFD near Cambridge
        exif[0x010F] = "SecretPhoneCo"                                           # camera make
        im.save(out, fmt, exif=exif)
    else:
        im.save(out, fmt)
    return out.getvalue()


def _uid(name):
    with Session(engine) as s:
        return s.exec(select(User.id).where(User.username == name)).one()


def _upload(c, data, name="me.jpg", ctype="image/jpeg"):
    return c.post("/settings/photo", files={"photo": (name, data, ctype)}, follow_redirects=False)


def test_clean_upload_strips_metadata_and_squares():
    raw = _photo(gps=True)
    assert b"SecretPhoneCo" in raw
    clean = images.clean_upload(raw)
    assert b"SecretPhoneCo" not in clean
    with Image.open(io.BytesIO(clean)) as im:
        assert im.format == "WEBP" and im.size == (512, 512) and not im.getexif()


def test_rejects_non_images_and_oversized():
    with pytest.raises(images.ImageError):
        images.clean_upload(b"<script>alert(1)</script>")
    with pytest.raises(images.ImageError):
        images.clean_upload(b"GIF89a" + b"\0" * 100)
    gif = io.BytesIO(); Image.new("RGB", (10, 10)).save(gif, "GIF")
    with pytest.raises(images.ImageError):
        images.clean_upload(gif.getvalue())                       # real image, but not an allowed type
    with pytest.raises(images.ImageError):
        images.clean_upload(b"\xff" * (images.MAX_UPLOAD + 1))


def test_upload_paints_current_world_then_others_lazily(cloud):
    c = make_client("photo_pete", "pirate")
    r = _upload(c, _photo(gps=True))
    assert "photo=ok" in r.headers["location"]
    assert len(cloud["calls"]) == 1 and "pirate captain" in cloud["calls"][0]
    uid = _uid("photo_pete")
    assert ("priv", f"orig/{uid}/1.webp") in cloud["store"] and ("pub", f"w/{uid}/1/pirate.webp") in cloud["store"]
    assert all(b"SecretPhoneCo" not in v for v in cloud["store"].values())
    # a romcom viewer opens the profile: that world is painted once, then cached
    v = make_client("photo_viewer", "romcom")
    page = v.get("/u/photo_pete").text
    assert f"https://img.example/w/{uid}/1/romcom.webp" in page
    v.get("/u/photo_pete")
    assert len(cloud["calls"]) == 2 and "romantic comedy" in cloud["calls"][1]
    # list pages / chips never generate, they only show what exists
    v.get("/"); v.get("/friends")
    assert len(cloud["calls"]) == 2


def test_replace_bumps_version_and_cleans_up_then_remove(cloud):
    c = make_client("photo_rita", "scifi")
    _upload(c, _photo())
    uid = _uid("photo_rita")
    _upload(c, _photo(fmt="PNG"), "me.png", "image/png")
    keys = {k for _, k in cloud["store"]}
    assert f"orig/{uid}/2.webp" in keys and f"w/{uid}/2/scifi.webp" in keys
    assert f"orig/{uid}/1.webp" not in keys and f"w/{uid}/1/scifi.webp" not in keys
    c.post("/settings/photo/remove")
    assert not any(str(uid) in k for _, k in cloud["store"])
    with Session(engine) as s:
        assert s.get(AvatarSource, uid) is None
        assert not s.exec(select(AvatarImage).where(AvatarImage.user_id == uid)).all()


def test_limits_and_failures(cloud, monkeypatch):
    c = make_client("photo_lim", "caveman")
    for _ in range(avatars.UPLOADS_PER_DAY):
        assert "photo=ok" in _upload(c, _photo()).headers["location"]
    assert "photo_limit" in _upload(c, _photo()).headers["location"]
    assert "photo_bad" in _upload(make_client("photo_bad1", "pirate"), b"not an image").headers["location"]
    # AI down: the upload still saves, the page still loads, the portrait is just pending
    def boom(*a, **k): raise images.ImageError("down")
    monkeypatch.setattr(images, "restyle", boom)
    d = make_client("photo_down", "fantasy")
    assert "photo=pending" in _upload(d, _photo()).headers["location"]
    page = d.get("/u/photo_down")
    assert page.status_code == 200 and "Painting this world" in page.text
    # daily budget used up: no generation attempted
    monkeypatch.setattr(images, "budget_left", lambda s: False)
    calls_before = len(cloud["calls"])
    make_client("photo_v2", "victorian").get("/u/photo_down")                # a world with no portrait yet
    assert len(cloud["calls"]) == calls_before


def test_hidden_when_not_configured():
    c = make_client("photo_off", "pirate")
    assert 'id="photo"' not in c.get("/settings").text
    assert "photo_off" in _upload(c, _photo()).headers["location"]
    assert c.get("/healthz").json()["images_configured"] is False


def test_r2_signature_shape(monkeypatch):
    """SigV4 request for R2: right host/path and an AWS4 auth header (no network)."""
    for k, v in {"CF_ACCOUNT_ID": "acc123", "R2_ACCESS_KEY_ID": "AKID", "R2_SECRET_ACCESS_KEY": "secret"}.items():
        monkeypatch.setenv(k, v)
    url, headers = images._sign("PUT", "bucket", "w/1/1/pirate.webp", b"data", "image/webp")
    assert url == "https://acc123.r2.cloudflarestorage.com/bucket/w/1/1/pirate.webp"
    assert headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKID/")
    assert "/auto/s3/aws4_request" in headers["authorization"]



def test_daily_budget_default_and_override(monkeypatch):
    monkeypatch.delenv("CF_IMAGE_DAILY_BUDGET", raising=False)
    assert images.daily_budget() == 45
    assert images.daily_budget() * images.NEURONS_PER_IMAGE <= 10_000   # stays inside the free tier
    monkeypatch.setenv("CF_IMAGE_DAILY_BUDGET", "300")
    assert images.daily_budget() == 300
    monkeypatch.setenv("CF_IMAGE_DAILY_BUDGET", "lots")
    assert images.daily_budget() == 45


# ---------------------------------------------------------------- post images

def _post_with_image(c, title="Look at my boat", data=None, name="boat.jpg", ctype="image/jpeg"):
    files = {"image": (name, data if data is not None else _photo(size=(1200, 600), gps=True), ctype)}
    return c.post("/submit", data={"title": title, "body": "it floats"}, files=files, follow_redirects=False)


def _pid(r):
    return int(r.headers["location"].split("/p/")[1])


def test_post_image_keeps_aspect_and_repaints_per_world(cloud):
    a = make_client("img_author", "pirate")
    r = _post_with_image(a)
    assert r.status_code == 303
    pid = _pid(r)
    assert ("priv", f"post/{pid}/orig.webp") in cloud["store"] and ("pub", f"post/{pid}/pirate.webp") in cloud["store"]
    assert all(b"SecretPhoneCo" not in v for v in cloud["store"].values())           # metadata stripped
    with Image.open(io.BytesIO(cloud["store"][("priv", f"post/{pid}/orig.webp")])) as im:
        assert im.size == (512, 256)                                                # 2:1 kept, longest side 512
    assert "Golden Age of Piracy" in cloud["calls"][-1] and "Look at my boat" in cloud["calls"][-1]
    # another world: painted on the first post-page view, then cached; the feed never paints
    b = make_client("img_viewer", "scifi")
    feed_before = len(cloud["calls"])
    assert f"post/{pid}/scifi.webp" not in b.get("/").text                          # not painted yet: no thumb
    assert len(cloud["calls"]) == feed_before
    page = b.get(f"/p/{pid}").text
    assert f"https://img.example/post/{pid}/scifi.webp" in page and 'width="512" height="256"' in page
    b.get(f"/p/{pid}")
    assert len(cloud["calls"]) == feed_before + 1
    assert f"post/{pid}/scifi.webp" in b.get("/").text                              # now the feed shows a thumb


def test_post_image_original_is_author_only_and_report_hides(cloud):
    a, b = make_client("img_owner", "fantasy"), make_client("img_other", "caveman")
    pid = _pid(_post_with_image(a))
    assert a.get(f"/p/{pid}/image/original").headers["content-type"] == "image/webp"
    assert b.get(f"/p/{pid}/image/original").status_code == 403
    assert "Report image" in b.get(f"/p/{pid}").text and "Report image" not in a.get(f"/p/{pid}").text
    a.post(f"/p/{pid}/image/report")                                                 # authors can't report their own
    assert "hidden after a report" not in b.get(f"/p/{pid}").text
    b.post(f"/p/{pid}/image/report")
    page = make_client("img_third", "romcom").get(f"/p/{pid}").text
    assert "hidden after a report" in page and f"post/{pid}/romcom.webp" not in page
    calls = len(cloud["calls"]); make_client("img_fourth", "victorian").get(f"/p/{pid}")
    assert len(cloud["calls"]) == calls                                              # reported: never repainted
    assert f"/p/{pid}\"" in b.get("/").text and f"post/{pid}/" not in b.get("/").text.split(f"/p/{pid}")[1][:400]


def test_post_image_rejects_bad_files_without_creating_a_post(cloud):
    from app.db import Post
    a = make_client("img_bad", "pirate")
    with Session(engine) as s:
        before = len(s.exec(select(Post)).all())
    r = _post_with_image(a, data=b"definitely not a picture", name="x.jpg")
    assert r.status_code == 400 and "look like a JPEG, PNG or WebP" in r.text
    with Session(engine) as s:
        assert len(s.exec(select(Post)).all()) == before
    # posts without an image still work as before
    assert a.post("/submit", data={"title": "Just words"}, follow_redirects=False).status_code == 303


def test_deleting_a_post_removes_its_images(cloud):
    a = make_client("img_del", "romcom")
    pid = _pid(_post_with_image(a))
    assert any(k.startswith(f"post/{pid}/") for _, k in cloud["store"])
    a.post(f"/p/{pid}/delete")
    assert not any(k.startswith(f"post/{pid}/") for _, k in cloud["store"])


def test_image_field_hidden_when_not_configured():
    c = make_client("img_noconf", "pirate")
    assert 'name="image"' not in c.get("/submit").text


def test_placeholders_say_when_the_daily_allowance_is_used_up(cloud, monkeypatch):
    c = make_client("paused_pat", "pirate")
    monkeypatch.setattr(images, "budget_left", lambda s: False)
    r = _upload(c, _photo())
    assert "photo=paused" in r.headers["location"]
    assert "allowance is used up" in c.get("/settings?photo=paused").text
    page = make_client("paused_viewer", "scifi").get("/u/paused_pat").text
    assert "allowance is used up" in page and "Painting this world" not in page
    pid = _pid(_post_with_image(c))
    assert "allowance is used up" in c.get(f"/p/{pid}").text
    monkeypatch.setattr(images, "budget_left", lambda s: True)
    monkeypatch.setattr(images, "restyle", lambda *a, **k: (_ for _ in ()).throw(images.ImageError("busy")))
    assert "Painting this world" in make_client("paused_v2", "romcom").get("/u/paused_pat").text
