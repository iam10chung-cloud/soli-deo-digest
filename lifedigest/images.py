"""Images for the email: a generated issue cover, plus per-article thumbnails.

The hosting problem
-------------------
An email client will only display an image it can fetch. Two options exist and
they are not equivalent:

**External URL** — point <img src> at the publisher's CDN. Cheap and small, but:
  - many Korean news CDNs reject requests without a matching Referer, so the
    image silently fails to load in some clients
  - the mail now depends on a third-party server staying up forever
  - hotlinking another publisher's bandwidth into our mail is impolite
  - when the URL dies, the mail is permanently broken — inboxes keep old mail

**CID embed** — attach the bytes to the message and reference
`cid:<content-id>`. The image lives and dies with the mail. Gmail, Outlook,
Apple Mail, Naver Mail and Daum all support it. No server, no expiry.

We chose CID. The cost is message size, which `_downscale` controls: every
image is capped at 640px wide and re-encoded to JPEG q78, so a full issue lands
around 600-900 KB — under the 1 MB point where Gmail starts clipping.

The issue cover
---------------
Smartphone cameras and stock photos are not available to a cron job, so the
cover is **composited with Pillow** in the magazine's own type system: paper
ground, Nanum Myeongjo headline, mono metadata, a rule. It is not a photograph,
and it is not pretending to be one — it is the kind of typographic cover a
print magazine runs when the photography is not the point.
"""

from __future__ import annotations

import io
import hashlib
import os
import re

# Brand values, duplicated from the SOLI DEO design system so this module has no
# CSS dependency. Keep in sync with colors_and_type.css.
PAPER = (240, 233, 220)
PAPER_2 = (229, 220, 203)
INK = (35, 27, 21)
INK_2 = (65, 54, 45)
INK_3 = (122, 110, 96)
RULE = (211, 200, 180)
PERSIMMON = (92, 54, 73)
PINE = (70, 86, 67)

# Filled in when a forced cover photo could not be used, so the CLI can say why
# instead of silently choosing something else.
_NOTE = {}

MAX_W = 640
JPEG_Q = 78


def _sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:16]


# Hosts that serve Google's own chrome (logos, avatars, publisher badges) rather
# than article photography. A Google News redirect resolves to a page whose only
# og:image is a Google-hosted wordmark, and shipping that as an article photo is
# worse than showing nothing.
_REJECT_HOSTS = (
    "googleusercontent.com",
    "gstatic.com",
    "google.com",
    "ytimg.com",
)

# Anything narrower than this is a logo or an icon, not a photograph.
_MIN_PHOTO_PX = 420


# og:image URL에 이 문자열이 있으면 로고·배너로 보고 거른다
_LOGO_URL_HINTS = ("logo", "sns_", "og_default", "default_og", "/banner", "topbar")


def _reject_url(url: str) -> bool:
    low = (url or "").lower()
    return any(h in low for h in _REJECT_HOSTS)




def _is_text_heavy(data: bytes, ratio: float = 0.055) -> bool:
    """True if the frame is mostly lettering — a banner, a press backdrop, a poster.

    Press photos of signings and launches are shot against a printed backdrop:
    "Salesforce Korea × 하나투어 비즈니스 협력 간담회" in metre-high type. Used as a
    cover, that lettering sits directly behind the SOLI DEO masthead and the two
    fight each other.

    Detected with Canny edges: text is a dense field of short, high-contrast
    horizontal strokes. A landscape has edges too, but they are long, sparse and
    mostly vertical. We measure the density of short edge segments in the upper
    band, which is where a masthead would land.
    """
    if not data:
        return False
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False
    try:
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return False
        h, w = img.shape[:2]
        # normalise width so thresholds mean the same thing at any source size
        scale = 900.0 / max(1, w)
        if scale < 1.0:
            img = cv2.resize(img, (int(w * scale), int(h * scale)))
        ih, iw = img.shape[:2]

        # the band where the masthead sits
        band = img[0:int(ih * 0.42), :]
        edges = cv2.Canny(band, 60, 160)
        if edges is None or edges.size == 0:
            return False

        # morphological close merges letter strokes into word blocks
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, k)

        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return False

        band_area = float(band.shape[0] * band.shape[1])
        ink = 0.0
        for c in contours:
            x, y, cw, ch = cv2.boundingRect(c)
            # Glyph-sized: a letter block is at least 12px wide, no taller than
            # a third of the band (bigger than that is a sky or a wall), and
            # never the full frame width — that is a horizon, not a word.
            if cw < 12 or ch < 8:
                continue
            if ch > band.shape[0] * 0.34:
                continue
            if cw > iw * 0.70:
                continue
            if cw / max(1, ch) < 1.2:
                continue
            ink += cw * ch

        return (ink / band_area) >= ratio
    except Exception:
        return False

def _is_headshot(data: bytes, face_ratio: float = 0.055) -> bool:
    """True if the frame is dominated by a face — i.e. a portrait, not a scene.

    Shape alone cannot separate a 600x637 press photo of a doctor from a
    600x637 photo of a doorway. What distinguishes them is where the face is and
    how much of the frame it occupies.

    Uses OpenCV Haar cascade, which ships inside opencv-python-headless — no
    model download, works offline on a CI runner. If OpenCV is unavailable we
    return False (treat as usable) rather than blocking every image.
    """
    if not data:
        return False
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False

    # opencv 5 dropped cv2.CascadeClassifier. Guard so an unexpected runtime
    # does not crash the run — we simply skip the headshot test.
    if not hasattr(cv2, "CascadeClassifier"):
        return False

    try:
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return False
        h, w = img.shape[:2]
        # normalise width for a consistent detection scale
        scale = 480.0 / max(1, w)
        small = cv2.resize(img, (int(w * scale), int(h * scale)))

        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        cascade = cv2.CascadeClassifier(cascade_path)
        faces = cascade.detectMultiScale(small, scaleFactor=1.1, minNeighbors=5, minSize=(28, 28))
        if len(faces) == 0:
            return False

        frame = small.shape[0] * small.shape[1]
        biggest = max(fw * fh for (_x, _y, fw, fh) in faces)
        return (biggest / float(frame)) >= face_ratio
    except Exception:
        return False

def _portrait_penalty(w: int, h: int) -> bool:
    """True if the shape suggests a portrait/headshot rather than a scene.

    Editorial thumbnails need landscape framing — a place, a table, a trail.
    A tall image in a newsletter column is almost always a person photographed
    for a press release, and it dominates the layout at full width.
    """
    if h <= w:
        return False
    return (h / w) >= 1.15


def _plausible_photo(data: bytes) -> bool:
    """Reject logos and placeholders by shape.

    A lead photo is almost never small-and-square. A wordmark almost always is.
    """
    try:
        from PIL import Image
    except ImportError:
        return True
    try:
        img = Image.open(io.BytesIO(data))
        w, h = img.size
        if w < _MIN_PHOTO_PX:
            return False
        ratio = w / h if h else 1
        # 신문사 로고 배너는 기사 사진과 달리 지나치게 납작하거나 길쭉하다
        if ratio >= 2.6 or ratio <= 0.45:
            return False
        if 0.92 <= ratio <= 1.08 and max(w, h) < 700:
            return False
        return True
    except Exception:
        return False


def _downscale(data: bytes, max_w: int = MAX_W, quality: int = JPEG_Q) -> bytes | None:
    """Re-encode to a size- and weight-bounded JPEG. Returns None on failure."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        # Transparency must be flattened onto PAPER, not onto black.
        # convert("RGB") discards the alpha channel and every transparent
        # pixel becomes (0,0,0) - a transparent PNG (a cut-out subject, a
        # logo, a shape exported from a design tool) would arrive with a
        # black field where the cut-out was.
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, PAPER)
            bg.paste(img, mask=img.split()[-1])
            img = bg
        elif img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if img.width > max_w:
            h = round(img.height * max_w / img.width)
            img = img.resize((max_w, h), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
        return out.getvalue()
    except Exception:
        return None


def _looks_like_logo(data: bytes) -> bool:
    """신문사 로고 배너를 걸러낸다.

    RSS·기사 페이지의 og:image 가 기사 사진이 아니라 출처 매체의 로고인
    경우가 있다 (라이프 섹션에서 특히 잦다). 로고는 단색 바탕 위에
    글자·심볼만 얹힌 배너라는 공통점이 있으므로, 사진과 두 신호로 가른다:
      1. 최다 색(바탕) 비율 — 로고는 과반 이상이 같은 색 바탕
      2. 색 분포 폭 — 사진은 흐린 것도 수십 버킷, 로고는 몇 개뿐
    실제 사진 한 장을 잘못 지우는 것보다 로고가 실리는 것이 나쁘다는
    판단으로 경계는 넉넉히 잡되, 그라데이션 하늘 같은 최소 사진은 살린다.
    """
    try:
        from collections import Counter
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.load()
        w, h = img.size
        small = img.resize((max(1, min(120, w)), max(1, min(60, h))))
        px = list(small.getdata())
        n = len(px) or 1
        buckets = Counter((r // 24, g // 24, b // 24) for r, g, b in px)
        if buckets.most_common(1)[0][1] / n >= 0.70:
            return True
        if len(buckets) <= 12:
            return True
        return False
    except Exception:
        return False


def _og_image(html_text: str) -> str | None:
    """Pull the best available social-preview image URL out of an article page."""
    if not html_text:
        return None
    patterns = (
        r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
        r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)',
        r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)',
    )
    for pat in patterns:
        m = re.search(pat, html_text, re.I)
        if m:
            url = m.group(1).strip()
            if url.startswith("//"):
                url = "https:" + url
            if url.startswith("http"):
                return url
    return None


def fetch_article_image(url: str, timeout: int = 12, max_w: int = MAX_W) -> bytes | None:
    """Fetch and bound one article's lead image. Returns JPEG bytes or None.

    Deliberately best-effort: a story with no image is a normal outcome, not an
    error. Callers must treat None as "render without a photo".
    """
    if not url:
        return None

    # A Google News redirect page never exposes the publisher's og:image — its
    # only candidate is a Google-hosted wordmark. Skip the fetch rather than
    # spend a request discovering that.
    if "news.google.com" in url:
        return None

    try:
        import requests
    except ImportError:
        return None

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/122 Safari/537.36"
        ),
        "Accept-Language": "ko-KR,ko;q=0.9",
    }
    try:
        page = requests.get(url, headers=headers, timeout=timeout)
        if page.status_code != 200:
            return None

        ctype = page.headers.get("Content-Type", "")
        if "image/" in ctype:
            # the link itself was the image
            return _downscale(page.content, max_w=max_w)

        img_url = _og_image(page.text)
        if not img_url:
            return None
        if _reject_url(img_url):
            return None
        # URL 자체가 로고·배너 파일을 가리키면 내려받지 않는다
        if any(h in img_url.lower() for h in _LOGO_URL_HINTS):
            return None

        img = requests.get(img_url, headers=headers, timeout=timeout)
        if img.status_code != 200 or len(img.content) < 2000:
            return None
        if not _plausible_photo(img.content):
            return None
        # Reject portraits: tall framing OR a face filling the frame. Together
        # these catch a 600x637 doctor headshot that aspect ratio alone lets
        # through.
        try:
            from PIL import Image as _Im
            _w, _h = _Im.open(io.BytesIO(img.content)).size
            if _portrait_penalty(_w, _h):
                return None
        except Exception:
            pass
        if _is_headshot(img.content):
            return None
        # 위 조형 검사를 통과한 단색 배너(신문사 로고)를 최종 거른다
        if _looks_like_logo(img.content):
            return None
        return _downscale(img.content, max_w=max_w)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# typographic cover
# ---------------------------------------------------------------------------

def _font_path(bold: bool) -> str | None:
    """Find a Korean-capable font, preferring the copy shipped with the repo.

    Why bundled and not system: GitHub Actions' ubuntu runner has no Korean
    font installed. The earlier version relied on /usr/share/fonts paths that
    exist on a developer machine and nowhere else, so on CI every glyph fell
    back to Pillow's bitmap default — which has no Hangul, producing the row of
    empty boxes ("tofu") the user saw in their inbox.

    Shipping two subset WOFF2 files (301 KB + 371 KB) removes the whole class
    of problem. Pillow's ImageFont.truetype reads WOFF2 fine.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)

    bundled = [
        os.path.join(repo, "assets", "fonts",
                     "NanumMyeongjo-Bold.woff2" if bold else "NanumMyeongjo-Regular.woff2"),
        os.path.join(here, "fonts",
                     "NanumMyeongjo-Bold.woff2" if bold else "NanumMyeongjo-Regular.woff2"),
    ]

    system = [
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc" if bold
        else "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf" if bold
        else "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
        "/usr/share/fonts/truetype/nanum/NanumSquareB.ttf" if bold
        else "/usr/share/fonts/truetype/nanum/NanumSquareR.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
    ]

    for path in bundled + system:
        if os.path.exists(path):
            return path
    return None


def _can_draw_korean(font) -> bool:
    """True if the loaded font actually has Hangul glyphs."""
    try:
        # A Korean syllable must have a non-empty, non-notdef outline.
        mask = font.getmask("가")
        return mask.size[0] > 0 and mask.size[1] > 0
    except Exception:
        return False


def _font(size: int, bold: bool = False):
    """Load a Korean-capable serif.

    Never silently returns a font that cannot draw Hangul: if nothing suitable
    exists we raise, because a cover rendered in tofu boxes is worse than a
    failed cover plus a clear error.
    """
    from PIL import ImageFont

    path = _font_path(bold)
    if path:
        try:
            font = ImageFont.truetype(path, size)
            if _can_draw_korean(font):
                return font
        except Exception:
            pass

    raise RuntimeError(
        "한글 폰트를 찾지 못했습니다. assets/fonts/ 의 WOFF2 파일이 있는지 확인하세요. "
        "(A font without Hangul glyphs would render the cover as empty boxes.)"
    )

def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    """Greedy wrap that respects Korean word breaks and never splits a syllable."""
    words = (text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_cover(cover_line: str, standfirst: str, issue_label: str,
               width: int = 1200, height: int = 480) -> bytes | None:
    """Composite a typographic issue cover. Returns JPEG bytes or None."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    try:
        img = Image.new("RGB", (width, height), PAPER)
        d = ImageDraw.Draw(img)
        scale = width / 600.0
        pad = int(40 * scale)

        # accent block on the left edge — the only colour on the cover
        d.rectangle([0, 0, max(5, int(5 * scale)), height], fill=PERSIMMON)

        # mono metadata line, tracked by hand (Pillow has no letter-spacing)
        meta_font = _font(max(11, int(11 * scale)))
        meta = " ".join(issue_label.upper())
        x = pad
        for ch in meta:
            d.text((x, pad - 4), ch, font=meta_font, fill=INK_3)
            x += d.textlength(ch, font=meta_font) + 1.6 * scale

        # headline (honours explicit `|` manual line breaks)
        head_font, lines, lh = _fit_cover_lines(d, cover_line, width - pad * 2, scale)
        y = pad + int(34 * scale)
        for line in lines:
            d.text((pad, y), line, font=head_font, fill=INK)
            y += lh

        # rule + standfirst
        y += 6
        d.line([pad, y, width - pad, y], fill=RULE, width=max(1, int(scale)))
        y += int(14 * scale)

        sf_font = _font(max(10, int(13 * scale)))
        for line in _wrap(d, standfirst, sf_font, width - pad * 2)[:2]:
            d.text((pad, y), line, font=sf_font, fill=INK_2)
            y += int(21 * scale)

        # A hairline near the foot closes the composition. Without it the
        # lower third reads as empty rather than as margin.
        foot_y = height - int(34 * scale)
        d.line([pad, foot_y, width - pad, foot_y], fill=RULE, width=max(1, int(scale)))
        foot_font = _font(max(9, int(10 * scale)))
        d.text((pad, foot_y + int(10 * scale)), "SOLI DEO", font=foot_font, fill=INK_3)

        out = io.BytesIO()
        img.save(out, "JPEG", quality=90, optimize=True, progressive=True)

        # The email needs exactly 600px; hand back a downscaled copy so the
        # message stays light while the preview keeps the crisp original.
        if width > 600:
            small = img.resize((600, int(height * 600 / width)), Image.LANCZOS)
            buf = io.BytesIO()
            small.save(buf, "JPEG", quality=88, optimize=True, progressive=True)
            return out.getvalue(), buf.getvalue()
        return out.getvalue()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# assembling the set
# ---------------------------------------------------------------------------

def _dominant_topic(articles) -> str:
    """The topic most represented in the issue - what the cover should show."""
    counts = {}
    for a in articles:
        t = getattr(a, "topic", "") or "etc"
        counts[t] = counts.get(t, 0) + 1
    if not counts:
        return "etc"
    return max(counts, key=counts.get)


def collect_images(articles, issue, issue_label: str,
                   want_cover: bool = True,
                   want_thumbnails: bool = True,
                   workers: int = 6,
                   forced_photo: str = "") -> dict:
    """Fetch every image the email needs.

    Order matters here, and it is the reverse of the obvious one.

    Thumbnails are fetched FIRST, because a story's own photograph makes a
    better cover than anything we could invent: it is the picture for the issue
    the reader is about to read, it costs nothing, and it keeps the cover
    honest. The cover is then either the strongest of those photographs with the
    magazine furniture composited over it, or a typographic cover if no usable
    photograph exists.

    (An earlier version generated the cover before fetching anything, which made
    this impossible — the cover could never be a photo from the issue itself.)

    Returns:
        {"cover": (cid, bytes) | None,
         "cover_preview": bytes | None,     # wide copy for the browser preview
         "cover_source": "photo" | "typographic" | None,
         "thumbs": {index: (cid, bytes)},
         "ai_error" / "cover_error": str}
    """
    result = {"cover": None, "thumbs": {}}

    # ── 1. article thumbnails first ────────────────────────────────────
    if want_thumbnails:
        import concurrent.futures as cf

        def one(pair):
            idx, art = pair
            # Fetch at cover quality, not thumbnail quality. The same bytes are
            # later downscaled for the inline thumbnail; reusing a 640px thumb as
            # the cover meant upscaling it 2x and shipping a soft image.
            img = fetch_article_image(getattr(art, "link", ""), max_w=1400)
            if not img:
                return None
            return idx, img

        big: dict[int, bytes] = {}
        with cf.ThreadPoolExecutor(max_workers=workers) as pool:
            for got in pool.map(one, list(enumerate(articles, 1))):
                if got:
                    big[got[0]] = got[1]

        # thumbnails get the bounded copy; the originals stay for the cover
        for idx, img in big.items():
            small = _reencode(img, max_w=MAX_W, quality=JPEG_Q) or img
            result["thumbs"][idx] = (f"art{idx}-{_sha(small)}@life-and", small)
        result["_big"] = big

    # NOTE: even when want_cover is False we must still pick the photograph,
    # because the cover line is written around it. finish_cover() draws the
    # type later.

    # ── 2. cover: the best article photograph, else typographic ────────
    pool = result.get("_big") or result["thumbs"]
    result["thumb_count"] = len(result["thumbs"])
    result["photo_pool"] = len(pool)
    # A hand-chosen photograph outranks every heuristic. "Use this one" is a
    # legitimate editorial instruction and the code should not second-guess it.
    forced = _load_forced_photo(forced_photo, articles, pool)
    if forced is not None:
        photo, why, photo_idx = forced, None, None
        result["cover_source_note"] = f"지정: {forced_photo}"
    else:
        if forced_photo:
            # They asked for a specific picture and we could not use it. Falling
            # back silently is how "I set summer.png but got a weightlifter"
            # happens - say so, loudly, and carry the reason.
            result["forced_photo_failed"] = forced_photo
            result["forced_photo_error"] = _NOTE.get("forced_photo_error", "알 수 없음")
            result["forced_photo_tried"] = _NOTE.get("forced_photo_tried", [])
        photo, why, photo_idx = _pick_cover_photo(pool, articles=articles, explain=True)
        result["cover_source"] = "auto-fallback" if forced_photo else result.get("cover_source")
    if photo is None:
        _spare = _fetch_spare_photo(workers=workers)
        if _spare:
            photo = _spare
            photo_idx = None
            result["spare_photo"] = _spare
    if photo_idx:
        result["photo_article"] = photo_idx
    if not photo:
        result["cover_refused"] = why

    # ── 2b. fallback: a photograph from this week's feeds at large ──────
    # The cover must not depend on which 8 stories made the cut. If none of
    # the selected articles supplied a usable picture, look at the same week's
    # direct-feed output regardless of selection. Same week, same sources, so
    # the cover is still "this week" — just not hostage to the draw.
    if not photo:
        spare = _fetch_spare_photo(workers=workers)
        if spare:
            result["cover_source_note"] = "spare feed photo"
            # _overlay_type returns (bytes) — the preview still shows the photo
            # but the email needs only the band, not the headline underneath.
            result["spare_photo"] = spare
            photo = spare
            result["photo_from"] = "spare (편성 외)"

    if photo:
        result["raw_cover_photo"] = photo
        clean_cov = _make_clean_cover(photo)
        if clean_cov:
            result["cover_clean"] = clean_cov
        if forced is not None:
            result["cover_source"] = "forced-photo"
        elif result.get("forced_photo_failed"):
            result["cover_source"] = "auto-fallback"
        elif result.get("spare_photo") is photo:
            result["cover_source"] = "spare"
        else:
            result["cover_source"] = "photo"

    if not want_cover:
        # Preserve raw_cover_photo and cover_clean so finish_cover() draws the
        # real cover line and standfirst once compose/override finishes.
        return result

    if photo:
        preview = _overlay_type(photo, issue.cover_line, issue.standfirst, issue_label)
        if preview:
            small = _reencode(preview, max_w=600, quality=86)
            if small:
                result["cover_preview"] = preview
                result["cover"] = (f"cover-{_sha(small)}@life-and", small)
                # Name the actual origin. Stamping "photo" here overwrote the
                # forced-photo failure flag, so a run where the requested file
                # was missing still logged "cover: photo" while showing some
                # unrelated article photograph.
                if forced is not None:
                    result["cover_source"] = "forced-photo"
                elif result.get("forced_photo_failed"):
                    # A specified file was asked for, could not be read, and an
                    # article photo was used instead. Never report this as a
                    # success.
                    result["cover_source"] = "auto-fallback"
                else:
                    result["cover_source"] = "photo"

    if result["cover"] is None:
        try:
            built = make_cover(issue.cover_line, issue.standfirst, issue_label)
        except RuntimeError as exc:
            result["cover_error"] = str(exc)
            built = None
        if built:
            result["cover_preview"] = built[0]
            result["cover"] = (f"cover-{_sha(built[1])}@life-and", built[1])
        result["cover_source"] = "typographic" if built else None

    result.pop("_big", None)
    return result



def _find_by_name(filename: str) -> str | None:
    """Search the repo for a file by name, skipping noise directories.

    Exact-path lookup fails the moment a file is one folder off, which is the
    most common mistake ("I uploaded it, why is it ignored"). Prefer the
    shallowest match so assets/x.png beats archive/2026/old/x.png.
    """
    if not filename:
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    skip = {".git", "node_modules", "__pycache__", "news_output", ".state",
            ".venv", "venv", "dist", "build"}
    target = filename.lower()
    matches = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for fn in filenames:
            if fn.lower() == target:
                matches.append(os.path.join(dirpath, fn))
    if not matches:
        return None
    matches.sort(key=lambda p: (p.count(os.sep), len(p)))
    return matches[0]

def _load_forced_photo(spec: str, articles, pool):
    """Resolve a forced cover photo. Returns bytes or None.

    Accepts either:
      "3"          -> article number 3 of this issue
      "my.jpg"     -> an image file (absolute or relative to the repo root)
      "https://…"  -> a URL
    """
    spec = (spec or "").strip()
    if not spec:
        return None

    # article number
    if spec.isdigit():
        idx = int(spec)
        big = pool or {}
        if idx in big:
            entry = big[idx]
            return entry[1] if isinstance(entry, tuple) else entry
        for i, a in enumerate(articles, 1):
            if i == idx:
                return fetch_article_image(getattr(a, "link", ""), max_w=1400)
        return None

    # URL
    if spec.startswith("http"):
        try:
            import requests
            r = requests.get(spec, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200 and len(r.content) > 2000:
                return _downscale(r.content, max_w=1400)
        except Exception:
            return None
        return None

    # file path
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)
    tried = []
    for base in (os.getcwd(), repo, here):
        p = spec if os.path.isabs(spec) else os.path.join(base, spec)
        tried.append(p)
        if os.path.exists(p):
            try:
                with open(p, "rb") as fh:
                    data = fh.read()
            except Exception as exc:
                _NOTE["forced_photo_error"] = f"{spec}: 읽기 실패 ({type(exc).__name__})"
                return None
            if not data:
                _NOTE["forced_photo_error"] = f"{spec}: 파일이 비어 있습니다"
                return None
            out = _downscale(data, max_w=1400)
            if out is None:
                _NOTE["forced_photo_error"] = (
                    f"{spec}: 이미지로 읽을 수 없습니다 (손상되었거나 지원하지 않는 형식)"
                )
                return None
            return out

    # Not at the stated path. Look for a file with that name anywhere in the
    # repo — people routinely upload to the root, or to assets/ when the line
    # says assets/covers/, and making them hunt for it is unnecessary.
    found = _find_by_name(os.path.basename(spec))
    if found:
        try:
            with open(found, "rb") as fh:
                data = fh.read()
            out = _downscale(data, max_w=1400)
            if out is not None:
                _NOTE["forced_photo_found_at"] = found
                return out
        except Exception:
            pass

    _NOTE["forced_photo_error"] = f"{spec}: 파일을 찾을 수 없습니다"
    _NOTE["forced_photo_tried"] = tried[:3]
    return None


def _fetch_spare_photo(workers: int = 4, max_per_feed: int = 3):
    """Find a usable photograph from this week's direct feeds, selection aside.

    The cover should not be hostage to which eight stories the editor picked.
    If none of them carries a picture, we look at the same feeds the issue was
    built from and take the best editorial photograph available this week. It
    is still "this week's" photography — just chosen for the cover rather than
    for an article slot.

    Returns JPEG bytes or None.
    """
    try:
        import feedparser
        import requests
        import concurrent.futures as cf
    except ImportError:
        return None

    from .sources import PUBLICATION_FEEDS

    # Only feeds that reliably serve real photography.
    PREFERRED = ("마리끌레르", "여행신문", "서울신문", "한겨레")
    feeds = [s for s in PUBLICATION_FEEDS if s.name in PREFERRED] or list(PUBLICATION_FEEDS)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/122 Safari/537.36"
        ),
    }

    def from_feed(src):
        try:
            raw = requests.get(src.url, headers=headers, timeout=15).content
            parsed = feedparser.parse(raw)
        except Exception:
            return []
        out = []
        for entry in (parsed.entries or [])[:max_per_feed]:
            title = (entry.get("title") or "").lower()
            # cheap editorial guard: skip obvious fashion/celebrity rows
            if any(b in title for b in ("화보", "패션", "컬렉션", "뷰티", "스타", "아이돌", "협약", "MOU", "업무제휴", "간담회", "선포")):
                continue
            img = fetch_article_image(entry.get("link", ""), max_w=1400, timeout=12)
            if img:
                out.append(img)
        return out

    found = []
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for batch in pool.map(from_feed, feeds):
            found.extend(batch)

    if not found:
        return None

    try:
        from PIL import Image
    except ImportError:
        return found[0]

    def score(blob):
        try:
            img = Image.open(io.BytesIO(blob))
            w, h = img.size
        except Exception:
            return (0, 0)
        return (1 if h < w else 0, w)

    found.sort(key=score, reverse=True)
    return found[0]

def _pick_cover_photo(thumbs: dict, min_w: int = 520, articles=None,
                      explain: bool = False):
    """Choose the article photograph that will carry the cover.

    Not simply the largest: a cover needs a horizontal image with room for type
    at the top and bottom. Ordering:
      1. landscape preferred over portrait (a 16:9 band crops better)
      2. larger source preferred
      3. earlier article preferred (the lead story should lead)
    """
    if not thumbs:
        return (None, "썸네일 0개 — 직접 피드 기사가 없거나 og:image 가 없음", None) if explain else None

    try:
        from PIL import Image
    except ImportError:
        return (None, "Pillow 없음", None) if explain else None

    # Topics that make a good magazine cover: a place, a landscape, a table.
    # Fashion and product imagery belongs in a different magazine.
    GOOD_TOPICS = {"domestic", "abroad", "outdoor", "move", "food", "sleep", "mind", "craft", "stay"}
    BAD_HINTS = ("마리끌레르", "esquire", "elle", "vogue", "화보", "패션")

    art_by_idx = {}
    if articles:
        for i, a in enumerate(articles, 1):
            art_by_idx[i] = a

    scored = []
    for idx, entry in thumbs.items():
        # entries arrive as (cid, bytes) from the thumbnail map, or bare bytes
        # from the larger cover candidate set. Normalise both.
        data = entry[1] if isinstance(entry, tuple) else entry
        try:
            img = Image.open(io.BytesIO(data))
            w, h = img.size
        except Exception:
            continue
        if w < min_w:
            continue

        art = art_by_idx.get(idx)
        topic_ok = True
        source_ok = True
        title_ok = True
        if art is not None:
            topic = getattr(art, "topic", "") or ""
            # `etc` is neutral, not bad: the classifier simply did not place it.
            topic_ok = (topic in GOOD_TOPICS) or topic == "etc"
            blob = " ".join([
                getattr(art, "source_name", "") or "",
                getattr(art, "source_domain", "") or "",
                getattr(art, "korean_title", "") or "",
            ]).lower()
            source_ok = not any(b in blob for b in BAD_HINTS)
            title_ok = "트레이닝" not in blob and "화보" not in blob

        if _portrait_penalty(w, h):
            continue
        if _is_headshot(data):
            continue
        # Lettering on the photograph fights the masthead we composite over it.
        # A press backdrop with metre-high type is the worst possible cover.
        if _is_text_heavy(data):
            continue
        landscape = h < w
        # Ordering, most significant first:
        #   editorial fit (topic + source) > landscape > resolution > lead story
        editorial = int(topic_ok) + int(source_ok) + int(title_ok)
        scored.append((editorial, landscape, w * h, -idx, data, idx))

    if not scored:
        return (None, f"사진 {len(thumbs)}개 모두 {min_w}px 미만", None) if explain else None

    scored.sort(reverse=True, key=lambda t: (t[0], t[1], t[2], t[3]))
    best = scored[0]
    # If even the best has no editorial fit, refuse — a typographic cover is
    # better than a fashion shoot as the face of a wellness/travel magazine.
    if best[0] < 2:
        msg = f"편집 적합도 부족({best[0]}/3, 사진 {len(scored)}개)"
        return (None, msg, None) if explain else None
    return (best[4], None, best[5]) if explain else best[4]


# ---------------------------------------------------------------------------
# optional: AI-generated photographic cover
# ---------------------------------------------------------------------------

# Topic -> a photographic brief. Written as scenes, not keywords, because an
# image model responds to a described moment far better than to a noun list.
COVER_SCENES = {
    "sleep":    "a quiet bedroom at dawn, linen sheets, a single window with soft grey light, no people",
    "food":     "a worn wooden table with seasonal ingredients and a linen cloth, overhead morning light",
    "move":     "an empty walking path through bare autumn trees, low sun, mist near the ground",
    "mind":     "an empty room with one chair facing a large window, pale light, dust in the air",
    "skin":     "a still-life of ceramic bowls and a linen towel on stone, soft diffused daylight",
    "domestic": "a quiet Korean side street at dawn, low hanok walls, a bicycle, no people",
    "abroad":   "a narrow European city street in early morning fog, wet cobblestones, no people",
    "outdoor":  "a small tent on a ridge at first light, mist below, muted warm tones",
    "stay":     "a minimal room with a large window overlooking a grey landscape, unmade bed",
    "craft":    "a potter's hands and clay on a wheel, natural window light, shallow focus",
    "etc":      "a quiet morning street scene in soft overcast light, muted warm palette, no people",
}

COVER_PROMPT = (
    "Editorial magazine cover photograph. {scene}. "
    "Overcast soft natural light, low contrast, muted warm palette of cream, "
    "camel and warm grey. Shot on 35mm film, gentle grain, shallow depth of field. "
    "Calm, unhurried, contemplative, high-end print magazine aesthetic. "
    "Wide horizontal composition with generous empty space. "
    "ABSOLUTELY NO TEXT, NO LETTERS, NO WORDS, NO LOGOS, NO WATERMARKS, NO PEOPLE'S FACES."
)


def make_ai_cover(topic: str, api_key: str, timeout: int = 240):
    """Generate a photographic cover with Gemini image generation.

    Returns (preview_bytes, email_bytes, error). On success the first two are
    bytes and error is None; on failure all three are None and error says why.

    API shape confirmed against the docs (2026-10):
      POST /v1beta/interactions
      model   gemini-nano-banana-2.1  (Nano Banana 2.1, current workhorse)
      response_format: type=image, aspect_ratio, image_size="2K"
      image   at interaction.output_image.data  (base64)

    image_size MUST use an uppercase K - "1k" is rejected by the API.

    Optional by design: without a key the typographic cover is used, which
    is a legitimate magazine cover rather than a fallback.
    """
    if not api_key or not api_key.strip():
        return None, None, "GEMINI_API_KEY 없음"

    scene = COVER_SCENES.get(topic, COVER_SCENES["etc"])
    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-nano-banana-2.1")

    try:
        import requests
    except ImportError:
        return None, None, "requests 없음"

    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    payload = {
        "model": model,
        "input": COVER_PROMPT.format(scene=scene),
        "response_format": {
            "type": "image",
            "mime_type": "image/jpeg",
            "aspect_ratio": "16:9",
            "image_size": "2K",
        },
    }

    try:
        r = requests.post(
            url,
            headers={"x-goog-api-key": api_key.strip(), "Content-Type": "application/json"},
            json=payload,
            # image generation is genuinely slow (30-120s); a single-number
            # timeout applied to connect as well and produced bare ReadTimeouts.
            timeout=(15, timeout),
        )
    except Exception as exc:
        name = type(exc).__name__
        if "Timeout" in name:
            return None, None, f"이미지 생성 응답 지연 ({timeout}초 초과) — {name}"
        return None, None, f"네트워크: {name}"

    if r.status_code != 200:
        detail = ""
        try:
            body = r.json()
            err = body.get("error", {}) if isinstance(body, dict) else {}
            detail = err.get("message", "") or str(body)[:160]
        except Exception:
            detail = (r.text or "")[:160]
        if r.status_code == 429:
            hint = "무료 한도 초과"
        elif r.status_code in (401, 403):
            hint = "키 거부"
        elif r.status_code == 404:
            hint = f"모델 '{model}' 없음"
        elif r.status_code == 400:
            hint = "요청 형식 오류"
        else:
            hint = f"HTTP {r.status_code}"
        return None, None, f"{hint} — {detail}"[:280]

    try:
        data = r.json()
    except Exception:
        return None, None, "응답 JSON 해석 실패"

    import base64

    raw = _find_image_b64(data)
    if not raw:
        return None, None, "응답에 이미지가 없음 (모델이 텍스트만 반환했을 수 있음)"
    try:
        blob = base64.b64decode(raw)
    except Exception:
        return None, None, "base64 디코드 실패"

    # 2K source: a wide copy for the browser, 600px for the email.
    big = _reencode(blob, max_w=1200, quality=90)
    small = _reencode(blob, max_w=600, quality=86)
    if not big:
        return None, None, "이미지 재인코딩 실패"
    return big, (small or big), None


def _find_image_b64(data):
    """Locate the base64 image payload in an Interactions response.

    Prefers the documented path (output_image.data), then walks the tree.
    The envelope has changed once already; a silent None here just means
    "no photo this week" with no clue why, so both paths are checked.
    """
    if not isinstance(data, dict):
        return None

    oi = data.get("output_image")
    if isinstance(oi, dict):
        d = oi.get("data")
        if isinstance(d, str) and len(d) > 500:
            return d

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "image" and isinstance(node.get("data"), str):
                return node["data"]
            for k, v in node.items():
                if k in ("data", "b64_json") and isinstance(v, str) and len(v) > 500:
                    return v
                if k in ("inline_data", "inlineData") and isinstance(v, dict):
                    d2 = v.get("data")
                    if isinstance(d2, str) and len(d2) > 500:
                        return d2
                got = walk(v)
                if got:
                    return got
        elif isinstance(node, list):
            for item in node:
                got = walk(item)
                if got:
                    return got
        return None

    return walk(data)


def _reencode(data: bytes, max_w: int, quality: int = 88):
    """Decode, bound the width, re-encode as JPEG."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        if img.mode != "RGB":
            img = img.convert("RGB")
        if img.width > max_w:
            h = round(img.height * max_w / img.width)
            img = img.resize((max_w, h), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
        return out.getvalue()
    except Exception:
        return None
def _crop_to(img, ratio: float):
    """Centre-crop to a target aspect ratio (keeps the middle, trims the rest)."""
    w, h = img.size
    have = w / h
    if abs(have - ratio) < 0.02:
        return img
    if have > ratio:
        new_w = round(h * ratio)
        left = (w - new_w) // 2
        return img.crop((left, 0, left + new_w, h))
    new_h = round(w / ratio)
    top = max(0, int((h - new_h) * 0.42))
    return img.crop((0, top, w, top + new_h))


def _make_clean_cover(photo: bytes, max_w: int = 1200,
                      ratio: float = 16 / 10) -> tuple[str, bytes] | None:
    """Produce a clean, text-free cropped JPEG for the web reader hero & newsstand."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        img = Image.open(io.BytesIO(photo))
        img.load()
        if img.mode != "RGB":
            img = img.convert("RGB")
        target = min(img.width, max_w)
        if img.width > target:
            hh = round(img.height * target / img.width)
            img = img.resize((target, hh), Image.LANCZOS)
        img = _crop_to(img, ratio)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=88, optimize=True, progressive=True)
        data = out.getvalue()
        return (f"cover-clean-{_sha(data)}@life-and", data)
    except Exception:
        return None


def _fit_cover_lines(d, cover_line: str, max_w: int, scale: float):
    """Wrap a cover headline, honouring manual `|` breaks and preventing mid-phrase clipping."""
    text = (cover_line or "").strip()
    if not text:
        f = _font(max(20, int(34 * scale)), bold=True)
        return f, [], int(42 * scale)

    explicit = "|" in text
    segments = [s.strip() for s in text.split("|") if s.strip()] if explicit else [text]
    sizes = (34, 31, 28, 25)
    chosen_font = _font(max(18, int(25 * scale)), bold=True)
    chosen_lines: list[str] = []
    chosen_size = 25
    max_lines = 3 if explicit else 2

    for sz in sizes:
        font = _font(max(18, int(sz * scale)), bold=True)
        wrapped: list[str] = []
        for seg in segments:
            wrapped.extend(_wrap(d, seg, font, max_w) or [seg])
        chosen_font, chosen_lines, chosen_size = font, wrapped, sz
        if explicit:
            if len(wrapped) <= min(3, max(len(segments), 2)):
                break
        elif len(wrapped) <= 2:
            break

    if len(chosen_lines) > 3:
        chosen_lines = chosen_lines[:3]
    elif not explicit and len(chosen_lines) > max_lines:
        chosen_lines = chosen_lines[:3]

    lh = int(chosen_size * 1.24 * scale)
    return chosen_font, chosen_lines, lh


def _overlay_type(photo: bytes, cover_line: str, standfirst: str,
                  issue_label: str, width: int | None = None) -> bytes | None:
    """Draw the magazine furniture over a photograph.

    `width` defaults to the photo's own width, capped at 1200. Korean news
    sites usually serve og:image at 600-800px, and upscaling one of those to
    1200 would ship a soft cover — better to render at native size and let the
    email display it at 600.

    A photograph alone is not a cover — it needs the masthead, the issue line
    and a scrim to keep the text legible. The SOLI DEO rule is that text over
    photography is protected by a bottom-anchored ink gradient, never by a
    translucent capsule.

    This is the same typographic system as make_cover, composited over a photo
    instead of paper.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    try:
        img = Image.open(io.BytesIO(photo))
        img.load()
        if img.mode != "RGB":
            img = img.convert("RGB")

        # A cover is always a 16:9 band. A portrait source (a file the user
        # supplied, or a tall og:image) would otherwise produce a tall slab that
        # breaks the 600px email column.
        target = min(width or img.width, 1200)
        if img.width > target:
            hh = round(img.height * target / img.width)
            img = img.resize((target, hh), Image.LANCZOS)
        img = _crop_to(img, 16 / 9)

        w, h = img.size
        # Type scales with the canvas so the composition holds at any width.
        scale = w / 600.0
        pad = int(38 * scale)

        # bottom-anchored protection gradient (the DS --photo-scrim, built by
        # hand because Pillow has no gradient primitive)
        # Two scrims, not one:
        #   bottom — carries the cover line (DS --photo-scrim)
        #   top    — carries the masthead, because a pale sky will eat white
        #            type. Short and gentle so it does not look like a band.
        # The scrim must respond to the photograph, not to a constant. A noon
        # street scene is near-white where the masthead sits; a dusk lane is
        # already dark. Fixed opacity either washes out the bright case or
        # muddies the dark one.
        gray = img.convert("L")

        def mean_lum(box):
            region = gray.crop(box)
            hist = region.histogram()
            total = sum(hist) or 1
            return sum(i * n for i, n in enumerate(hist)) / total  # 0-255

        top_box = (0, 0, w, max(1, int(h * 0.34)))
        bot_box = (0, int(h * 0.62), w, h)
        top_lum = mean_lum(top_box)
        bot_lum = mean_lum(bot_box)

        # 0 at black, 1 at white. Bright regions need a stronger scrim.
        def need(lum, floor=0.48, span=0.52):
            return floor + span * min(1.0, max(0.0, lum / 205.0))

        top_strength = need(top_lum, floor=0.44, span=0.56)
        bot_strength = need(bot_lum, floor=0.56, span=0.44)

        scrim = Image.new("L", (1, h), 0)
        sd = ImageDraw.Draw(scrim)

        bottom_start = int(h * 0.36)
        for y in range(bottom_start, h):
            t = (y - bottom_start) / max(1, h - bottom_start)
            sd.point((0, y), fill=min(246, int(244 * bot_strength * (t ** 1.24))))

        top_end = int(h * 0.34)
        for y in range(0, top_end):
            t = 1.0 - (y / max(1, top_end))
            # A long wordmark covers more of the top band than a short one
            # did, so the scrim runs at higher opacity and holds further down.
            sd.point((0, y), fill=max(0, int(238 * top_strength * (t ** 1.20))))

        scrim = scrim.resize((w, h))
        dark = Image.new("RGB", (w, h), (20, 19, 16))
        img = Image.composite(dark, img, scrim)

        d = ImageDraw.Draw(img)

        # masthead
        # Sized to the NAME, not to a constant. The 58px figure was chosen
        # when the wordmark was "LIFE &" (6 glyphs); "SOLI DEO" runs ~40%
        # wider and at that size reads as a shout. Target the same optical
        # weight the old mark occupied: ~44% of the text column, shrinking
        # the font until it fits. A future rename re-balances by itself.
        _mast_text = "SOLI DEO"
        _mast_size = int(58 * scale)
        _probe = _font(_mast_size, bold=True)
        _w0 = d.textbbox((0, 0), _mast_text, font=_probe)[2]
        _target = (w - pad * 2) * 0.44
        if _w0 > _target:
            _mast_size = max(24, int(_mast_size * _target / _w0))
        mast_font = _font(_mast_size, bold=True)
        # Pillow places text by the top of its line box, which for a 58px serif
        # leaves almost no space above the cap height. Measure the actual glyph
        # bbox and align the cap top to the intended margin.
        _bbox = d.textbbox((0, 0), _mast_text, font=mast_font)
        _cap_top, _cap_bottom = _bbox[1], _bbox[3]
        # Draw with the glyph box's top landing exactly on pad.
        _my = pad - _cap_top
        d.text((pad + 1, _my + 1), _mast_text, font=mast_font, fill=(20, 19, 16))
        d.text((pad, _my), _mast_text, font=mast_font, fill=(248, 244, 235))
        # Track the wordmark as one line rather than two letters plus an
        # ampersand jammed against them — Instrument-like spacing.
        _mast_bottom = d.textbbox((pad, _my), _mast_text, font=mast_font)[3]

        # The issue line is NOT drawn here.
        #
        # The email already prints "No. 44 · 2026.10.26 · SEOUL" in a strip
        # directly above the cover. Compositing the same string onto the
        # photograph printed it twice, and the second copy sat on the busiest
        # part of the picture where it could not win.

        # cover line, bottom-anchored above the standfirst
        # Cover line stays at 34. It is the story title, not the logo; the
        # masthead should be the loudest element and the headline the second.
        head_font, lines, lh = _fit_cover_lines(d, cover_line, w - pad * 2, scale)
        # Email renders the full standfirst cleanly in the THIS ISSUE deck right
        # below the cover image, so omit tiny duplicate body copy on the photo.
        sf_font = _font(max(10, int(12 * scale)))
        sf_lines = []
        sf_lh = 0
        bar_gap = int(14 * scale) if lines else 0

        block_h = bar_gap + lh * len(lines) + (int(8 * scale) if lines and sf_lines else 0) + sf_lh * len(sf_lines)
        y = max(pad + int(68 * scale), h - pad - block_h)

        if lines:
            _first_top = d.textbbox((pad, y + bar_gap), lines[0], font=head_font)[1]
            bar_w = max(22, int(34 * scale))
            bar_h = max(2, int(2 * scale))
            bar_y = max(pad + int(60 * scale), _first_top - int(12 * scale))
            d.rectangle([pad, bar_y, pad + bar_w, bar_y + bar_h], fill=(216, 190, 202))
            y += bar_gap

        for line in lines:
            d.text((pad + 1, y + 1), line, font=head_font, fill=(18, 16, 14))
            d.text((pad, y), line, font=head_font, fill=(253, 251, 246))
            y += lh
        if lines and sf_lines:
            y += int(6 * scale)
        for line in sf_lines:
            d.text((pad + 1, y + 1), line, font=sf_font, fill=(18, 16, 14))
            d.text((pad, y), line, font=sf_font, fill=(230, 224, 212))
            y += sf_lh

        out = io.BytesIO()
        img.save(out, "JPEG", quality=90, optimize=True, progressive=True)
        return out.getvalue()
    except Exception:
        return None

def finish_cover(images: dict, issue, issue_label: str) -> None:
    """Draw the cover once the copy exists.

    collect_images() fetches the photograph but cannot draw the type, because
    the cover line does not exist yet. This is the second half: the same bytes,
    now with a headline that describes what the picture actually shows.

    Mutates `images` in place.
    """
    if images.get("cover"):
        return

    photo = images.get("raw_cover_photo") or images.get("spare_photo")
    if photo is None:
        big = images.get("_big") or {}
        idx = images.get("photo_article")
        if idx and idx in big:
            photo = big[idx]
        elif big:
            photo = next(iter(big.values()))

    if photo:
        if not images.get("cover_clean"):
            clean_cov = _make_clean_cover(photo)
            if clean_cov:
                images["cover_clean"] = clean_cov
        preview = _overlay_type(photo, issue.cover_line, issue.standfirst, issue_label)
        if preview:
            small = _reencode(preview, max_w=600, quality=86)
            if small:
                images["cover_preview"] = preview
                images["cover"] = (f"cover-{_sha(small)}@life-and", small)
                images["cover_source"] = images.get("cover_source") or "photo"
                images.pop("_big", None)
                return
    images.pop("_big", None)

    try:
        built = make_cover(issue.cover_line, issue.standfirst, issue_label)
    except RuntimeError as exc:
        images["cover_error"] = str(exc)
        return
    if built:
        images["cover_preview"] = built[0]
        images["cover"] = (f"cover-{_sha(built[1])}@life-and", built[1])
        images["cover_source"] = "typographic"
