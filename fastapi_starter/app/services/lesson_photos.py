"""Select source photos and credited Wikimedia Commons teaching visuals."""
from dataclasses import dataclass
from html import unescape
from io import BytesIO
import json
import logging
import math
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from pypdf import PdfReader
from pypdf.errors import PdfReadError

logger = logging.getLogger(__name__)
_API = "https://commons.wikimedia.org/w/api.php"
_USER_AGENT = "ALOS-Education/1.0 (local teaching-video renderer)"
_IMAGE_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org")
_LIMIT = 8 * 1024 * 1024
_LICENSES = {"cc0": "CC0 1.0", "pd": "Public domain",
             "cc-by-4.0": "CC BY 4.0", "cc-by-3.0": "CC BY 3.0"}
_TOPICS = (
    ("photosynthesis", "green leaf"),
    ("water cycle", "lake landscape"),
    ("solar system", "Earth Blue Marble"),
    ("volcano", "volcano eruption"),
    ("magnet", "bar magnet"),
)
_AMBIGUOUS_SUBJECTS = frozenset({"spring", "bat", "crane", "seal", "mouse", "cell", "current", "field"})
_SEARCH_QUALIFIERS = frozenset({"isolated", "on", "a", "plain", "white", "solid", "background", "photo",
                                "the", "of", "in", "with"})


@dataclass
class LessonPhoto:
    image: Image.Image
    credit: str
    source: str = ""
    license_url: str = ""


@dataclass
class LessonFootage:
    credit: str
    source: str
    license_url: str


def find_scene_footage(query: str, target: Path) -> LessonFootage | None:
    """Download a small Commons clip with both subject and action in its title."""
    words = query.lower().split()
    if len(words) < 2:
        return None
    params = urlencode({
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search", "gsrnamespace": 6, "gsrlimit": 5,
        "gsrsearch": f"{query} filetype:video", "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
    })
    try:
        pages = json.loads(_request(f"{_API}?{params}")).get("query", {}).get("pages", [])
        for page in pages:
            title_words = set(re.findall(r"[a-z]+", page.get("title", "").lower()))
            if not set(words).issubset(title_words):
                continue
            info = next(iter(page.get("imageinfo", [])), {})
            if info.get("mime") not in ("video/webm", "video/ogg", "video/mp4") or not 0 < info.get("size", 0) <= _LIMIT:
                continue
            meta = info.get("extmetadata", {})
            license_id = _metadata(meta, "License").lower()
            artist, license_url = _metadata(meta, "Artist"), _metadata(meta, "LicenseUrl")
            source, url = info.get("descriptionurl", ""), info.get("url", "")
            if (license_id not in _LICENSES or _metadata(meta, "Restrictions")
                    or (license_id.startswith("cc-by") and (not artist or not license_url))
                    or urlsplit(source).hostname != "commons.wikimedia.org"
                    or urlsplit(url).scheme != "https" or urlsplit(url).hostname not in _IMAGE_HOSTS):
                continue
            target.write_bytes(_request(url))
            return LessonFootage(f"{artist or 'Wikimedia Commons'} | {_LICENSES[license_id]}", source, license_url)
    except (OSError, ValueError, TypeError, KeyError):
        logger.info("No usable Commons footage for the scene")
    return None


def topic_photo(chapter_name: str, script: str, pdf_path: str | None) -> LessonPhoto | None:
    subject = f"{chapter_name} {script}".casefold()
    topic = next(((key, query) for key, query in _TOPICS if key in subject), None)
    if pdf_path:
        photo = _pdf_photo(pdf_path, topic[0] if topic else chapter_name)
        if photo:
            return photo
    if not topic:
        return None
    return find_scene_photo(topic[1])


def _pdf_photo(path: str, topic: str, *, isolated: bool = False) -> LessonPhoto | None:
    if not path.lower().endswith(".pdf"):
        return None
    try:
        reader = PdfReader(path)
        for index, page in enumerate(reader.pages[:12], 1):
            if topic.casefold() not in (page.extract_text() or "").casefold():
                continue
            image_ids = list(page.images.keys())[:4]
            if isolated and len(image_ids) != 1:
                continue
            for image_id in image_ids:
                try:
                    image = page.images[image_id].image
                    if image and image.width >= 320 and image.height >= 200:
                        photo = LessonPhoto(_prepare(image, preserve_alpha=isolated), f"Uploaded chapter - page {index}")
                        if not isolated or isolate_photo_subject(photo):
                            return photo
                except (OSError, ValueError, KeyError):
                    continue
    except (PdfReadError, OSError, ValueError, KeyError, TypeError) as exc:
        logger.info("Could not read a chapter photo: %s", exc)
    return None


def _request(url: str) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": _USER_AGENT}), timeout=6) as response:
        if urlsplit(response.geturl()).hostname not in ("commons.wikimedia.org", *_IMAGE_HOSTS):
            raise ValueError("Unexpected image host")
        data = response.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("Image exceeds download size limit")
    return data


def _metadata(meta: dict, key: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]*>", "", meta.get(key, {}).get("value", ""))).split())


def _commons_photo(query: str, *, exact: bool = False, photos_only: bool = False,
                   isolated: bool = False, required_title_terms: tuple[str, ...] = ()) -> LessonPhoto | None:
    search = {"titles": query} if exact else {
        "generator": "search", "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": 8,
    }
    params = urlencode({
        "action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo", **search,
        "iiprop": "url|mime|extmetadata", "iiurlwidth": 720,
        "iiextmetadatafilter": "Artist|License|LicenseUrl|Restrictions|LicenseShortName|ImageDescription",
    })
    pages = json.loads(_request(f"{_API}?{params}")).get("query", {}).get("pages", [])
    download_count = 0
    for page in sorted(pages, key=lambda entry: entry.get("index", 999)):
        title = page.get("title", "").replace("_", " ")
        if any(not re.search(r"\b" + re.escape(word) + r"(?:s|es)?\b", title, re.I)
               for word in required_title_terms):
            continue
        info = next(iter(page.get("imageinfo", [])), None)
        if not info or info.get("mime") not in ("image/jpeg", "image/png"):
            continue
        meta = info.get("extmetadata", {})
        if photos_only and not isolated and info.get("mime") != "image/jpeg":
            continue
        if photos_only and re.search(
            r"\b(?:diagram|illustration|drawing|screenshot|clipart|map|OpenStax)\b",
            f"{page.get('title', '')} {_metadata(meta, 'ImageDescription')}", re.I
        ):
            continue
        license_id = _metadata(meta, "License").lower()
        artist = _metadata(meta, "Artist")
        license_url = _metadata(meta, "LicenseUrl")
        source = info.get("descriptionurl", "")
        if (license_id not in _LICENSES or _metadata(meta, "Restrictions")
                or urlsplit(source).hostname != "commons.wikimedia.org"
                or (license_id.startswith("cc-by") and (not artist or not license_url))):
            continue
        url = info.get("thumburl", info.get("url", ""))
        if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in _IMAGE_HOSTS:
            continue
        try:
            download_count += 1
            with Image.open(BytesIO(_request(url))) as image:
                photo = LessonPhoto(_prepare(image, preserve_alpha=isolated),
                                    f"{artist or 'Wikimedia Commons'} | {_LICENSES[license_id]}",
                                    source, license_url)
                if not isolated or isolate_photo_subject(photo):
                    return photo
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
        if isolated and download_count >= 3:
            break
    return None


def _prepare(image: Image.Image, *, preserve_alpha: bool = False) -> Image.Image:
    has_alpha = "A" in image.getbands() or "transparency" in image.info
    image = ImageOps.exif_transpose(image).convert("RGBA" if preserve_alpha and has_alpha else "RGB")
    image.thumbnail((720, 720))
    return image


def find_scene_photo(query: str, *, source_pdf: str | None = None, isolated: bool = False, strict_title: bool = False) -> LessonPhoto | None:
    if len(query.split()) < 2:
        return None
    try:
        words = query.lower().split()
        subject = tuple(dict.fromkeys(word for word in words if word not in _SEARCH_QUALIFIERS))
        if not subject or (len(subject) == 1 and subject[0] in _AMBIGUOUS_SUBJECTS):
            return None
        if strict_title and len(subject) < 2:
            return None
        if source_pdf and (photo := _pdf_photo(source_pdf, " ".join(subject[:2]), isolated=isolated)):
            return photo
        search = " ".join(subject) + (" white background" if isolated else "")
        return _commons_photo(f"{search} filetype:bitmap", photos_only=True,
                              isolated=isolated, required_title_terms=subject)
    except (OSError, ValueError, KeyError, TypeError):
        logger.info("No usable Commons photo for the scene")
        return None


def isolate_photo_subject(photo: LessonPhoto) -> Image.Image | None:
    """Extract foreground only when the photograph has a clean uniform border."""
    if photo.image.mode == "RGBA":
        alpha = photo.image.getchannel("A")
        box = alpha.getbbox()
        if box and alpha.getextrema()[0] == 0:
            return ImageOps.contain(photo.image.crop(box), (120, 108), Image.Resampling.LANCZOS)
    image = ImageOps.contain(photo.image.convert("RGB"), (220, 220))
    width, height = image.size
    if min(width, height) < 24:
        return None
    background = Image.new("RGB", image.size, image.getpixel((0, 0)))
    red, green, blue = ImageChops.difference(image, background).split()
    difference = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    mask = difference.point(lambda value: 255 if value > 34 else 0)
    box = mask.getbbox()
    if not box:
        return None
    left, top, right, bottom = box
    if min(left, top, width-right, height-bottom) < 3:
        return None
    if mask.histogram()[255] < width * height * 0.04:
        return None
    image.putalpha(mask)
    return ImageOps.contain(image.crop(box), (120, 108), Image.Resampling.LANCZOS)


def draw_photo_scene(photo: LessonPhoto, title: str, plan: dict, progress: float) -> Image.Image:
    frame = Image.new("RGB", (640, 360), "#10243a")
    display = ImageOps.contain(photo.image, (640, 314))
    frame.paste(display, ((640 - display.width) // 2, 28 + (314 - display.height) // 2))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 640, 28), fill="#102034")
    draw.text((12, 5), title[:64], font=ImageFont.load_default(size=17), fill="white")
    # Generic search results come with metadata, not object coordinates.
    # Show the teaching cue without pointing at an unverified part of the photo.
    cue = plan.get("moving") or ""
    if cue and plan["layout"] != "static":
        font = ImageFont.load_default(size=15)
        width = min(622, draw.textlength(cue, font=font) + 52)
        draw.rounded_rectangle((9, 297, 9 + width, 331), radius=8, fill="#102034")
        radius = 4 + round(2 * math.sin(progress * math.tau))
        draw.ellipse((24-radius, 314-radius, 24+radius, 314+radius), fill="#ffe28a")
        draw.text((39, 314), cue, font=font, anchor="lm", fill="#fff5cf")
    draw.rectangle((0, 343, 640, 360), fill="#102034")
    draw.text((9, 344), photo.credit[:95], font=ImageFont.load_default(size=12), fill="#e4edf8")
    return frame


_BUTTERFLY_PHOTOS = {
    "Butterfly egg": "File:Monarch butterfly egg on a leaf.jpg",
    "Caterpillar": "File:Monarch Caterpillar and Milkweed Tussock Caterpillars on Common Milkweed (48465202576).jpg",
    "Chrysalis": "File:Monarch chrysalis on common milkweed (day 7) (50214334527).jpg",
    "Adult butterfly": "File:Danaus plexippus in Secret Woods.JPG",
}


def butterfly_stage_photo(label: str) -> LessonPhoto | None:
    title = _BUTTERFLY_PHOTOS.get(label)
    if title:
        try:
            return _commons_photo(title, exact=True)
        except (OSError, ValueError, KeyError, TypeError):
            logger.info("Butterfly stage photo unavailable: %s", label)
    return None
