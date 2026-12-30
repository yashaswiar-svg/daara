"""Public product cards, photo choice, and bounded, short-lived selection storage."""

import base64
import html
import io
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urljoin, urlsplit

import cv2 as cv
import numpy as np

from . import vision, webfetch
from .webfetch import IMAGE_TYPES, Unavailable, normal_url, public_link, shop_name


def plain(value, limit=160):
    if isinstance(value, dict):
        return plain(value.get("name") or value.get("value"), limit)
    if isinstance(value, list):
        return ", ".join(filter(None, [plain(v, limit) for v in value[:5]]))[:limit]
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    text = re.sub(r"<[^>]{1,500}>", " ", html.unescape(str(value)))
    return " ".join(text.encode("utf-8", "replace").decode().split())[:limit]


def first(*values):
    return next((plain(v) for v in values if plain(v)), "")


def picture_urls(value):
    if isinstance(value, list):
        for part in value[:15]:
            yield from picture_urls(part)
    elif isinstance(value, dict):
        yield from picture_urls(
            value.get("contentUrl")
            or value.get("url")
            or value.get("@id")
            or value.get("src")
        )
    elif isinstance(value, str):
        yield value


def products(value):
    """Walk only product containers. Avoid picking products from recommendation lists."""
    if isinstance(value, list):
        for row in value[:64]:
            yield from products(row)
    if isinstance(value, dict):
        kind = value.get("@type", [])
        names = (
            [kind] if isinstance(kind, str) else kind if isinstance(kind, list) else []
        )
        if any(
            str(n).split("/")[-1].lower() in ("product", "productgroup", "productmodel")
            for n in names
        ):
            yield value
        for k in ("mainEntity", "@graph", "hasVariant"):
            if k in value:
                yield from products(value[k])


def best_srcset(value):
    choices = []
    for pair in value.split(",")[:32]:
        bits = pair.split()
        if bits:
            scale = bits[1] if len(bits) > 1 else ""
            n = (
                float(scale[:-1])
                if re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?[wx]", scale)
                else 1
            )
            choices.append((n, bits[0]))
    return max(choices, default=(0, ""))[1]


class Metadata(HTMLParser):
    def __init__(self, extra_hint="", extra_meta=()):
        super().__init__()
        self.tags = {}
        self.title = []
        self.heading = []
        self.photos = []
        self.gallery = []
        self.items = []
        self.capture = ""
        self.script = []
        self.inside_title = False
        self.inside_h1 = False
        self.photo_tags = {
            "og:image",
            "og:image:url",
            "og:image:secure_url",
            "twitter:image",
            "twitter:image:src",
            "image",
            "image_src",
        } | {x.lower() for x in extra_meta}
        self.gallery_pattern = re.compile(
            r"product|saree|\bsari\b|gallery|landingimage|pdp-|zoom|item-image|^image$"
            + (("|" + extra_hint.lstrip("|")) if extra_hint else ""),
            re.I,
        )

    def handle_starttag(self, tag, attrs):
        d = {k: v or "" for k, v in attrs}
        if tag == "title":
            self.inside_title = True
        if tag == "h1":
            self.inside_h1 = True
        if (
            tag == "script"
            and d.get("type", "").split(";")[0].strip().lower() == "application/ld+json"
        ):
            self.capture = "json"
            self.script = []
        if tag in ("meta", "link"):
            prop = (
                (
                    d.get("property")
                    or d.get("name")
                    or d.get("itemprop")
                    or d.get("rel", "")
                )
                .strip()
                .lower()
            )
            val = d.get("content") or d.get("href")
            if val:
                self.tags.setdefault(prop, val)
                if prop in self.photo_tags:
                    self.photos.append(val)
        if tag == "img" and len(self.gallery) < 48:
            hint = " ".join(
                d.get(x, "") for x in ("id", "class", "itemprop", "alt", "data-testid")
            ).lower()
            if re.search(
                r"logo|avatar|icon|placeholder|recommend|similar|sponsor|banner|thumbnail-strip",
                hint,
            ):
                return
            if self.gallery_pattern.search(hint) or d.get("itemprop") == "image":
                dynamic = ""
                if d.get("data-a-dynamic-image"):
                    try:
                        sizes = json.loads(d["data-a-dynamic-image"])
                        if isinstance(sizes, dict):
                            dynamic = max(
                                (
                                    k
                                    for k, v in sizes.items()
                                    if isinstance(v, list)
                                    and v
                                    and isinstance(v[0], int)
                                ),
                                key=lambda k: sizes[k][0],
                                default="",
                            )
                    except (ValueError, RecursionError):
                        pass
                self.gallery.extend(
                    filter(
                        None,
                        [
                            d.get("data-old-hires"),
                            dynamic,
                            d.get("data-zoom-image"),
                            best_srcset(d.get("data-srcset") or d.get("srcset", "")),
                            d.get("data-src"),
                            d.get("data-original"),
                            d.get("src"),
                        ],
                    )
                )

    def handle_data(self, data):
        if self.capture:
            self.script.append(data)
        elif self.inside_title:
            self.title.append(data)
        elif self.inside_h1:
            self.heading.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.inside_title = False
        if tag == "h1":
            self.inside_h1 = False
        if tag == "script" and self.capture:
            self.capture = ""
            if len(self.items) >= 40:
                return
            raw = "".join(self.script).strip().strip("\ufeff").rstrip(";")
            try:
                data = json.loads(raw)
                self.items.extend(list(products(data))[:40])
            except (ValueError, RecursionError):
                pass


def parse_page(url, body):
    """Parse a public product page through its provider (or the generic provider)."""
    from . import providers

    return providers.parse_page(url, body)


def _url_selectors(url):
    parts = urlsplit(url)
    params = parse_qsl(parts.query)
    id_keys = {
        "pid",
        "sku",
        "variant",
        "variantid",
        "productid",
        "product_id",
        "asin",
        "id",
        "styleid",
        "lid",
    }
    colour_keys = {"color", "colour", "variantcolor", "selectedcolor", "shade"}
    ids = {v.casefold() for k, v in params if k.lower() in id_keys and v}
    colours = {v.casefold().replace("-", " ").replace("_", " ") for k, v in params if k.lower() in colour_keys and v}
    # Extract ASIN or numeric product ID from path when present.
    for m in re.finditer(r"/(?:dp|gp/product|p|buy)/([A-Z0-9]{6,16})", parts.path, re.I):
        ids.add(m.group(1).casefold())
    return ids, colours


def _image_stem(photo_url):
    """Canonical key for grouping different CDN sizes of the same photo."""
    path = urlsplit(photo_url).path
    # Strip Amazon size modifiers like ._SL1500_ or ._SX300_QL70_
    path = re.sub(r"\._[A-Z0-9_,]+_(?=\.[a-z]{3,4}$)", "", path, flags=re.I)
    return path.lower()


def _image_signature(im):
    """Fast LAB + HSV histogram signature for product-photo consistency checks."""
    small = np.asarray(vision.scaled(im, 160).convert("RGB"))
    hsv = cv.cvtColor(small, cv.COLOR_RGB2HSV)
    hist_h = cv.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256]).flatten()
    lab = cv.cvtColor(small, cv.COLOR_RGB2LAB)
    hist_ab = cv.calcHist([lab], [1, 2], None, [12, 12], [0, 256, 0, 256]).flatten()
    vec = np.concatenate([hist_h, hist_ab]).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 1e-8 else vec


def _similarity(sig_a, sig_b):
    if sig_a is None or sig_b is None:
        return 1.0
    return float(np.clip(np.dot(sig_a, sig_b), 0.0, 1.0))


def base_fields(meta, url):
    """Extract common product facts and photo URLs from a parsed HTML document."""
    tags = meta.tags
    title = first(
        tags.get("og:title"),
        tags.get("twitter:title"),
        " ".join(meta.heading),
        " ".join(meta.title),
    )

    if not meta.items and re.search(
        r"^(?:access denied|robot check|amazon captcha|just a moment|sign[ -]?in|log[ -]?in|verify you are human|request blocked|security check)\b",
        title,
        re.I,
    ):
        raise Unavailable("This shop needs sign-in or restricts automated access.")

    # Prefer the requested variant (by SKU/ID and colour) over the first item in a ProductGroup.
    selectors, colour_selectors = _url_selectors(url)
    flat_items = []
    for item in meta.items:
        flat_items.append(item)
        variants = item.get("hasVariant")
        if isinstance(variants, list):
            for v in variants[:24]:
                if isinstance(v, dict):
                    merged = {**item, **v}
                    if not v.get("brand") and item.get("brand"):
                        merged["brand"] = item["brand"]
                    flat_items.append(merged)

    def rank(p):
        name = plain(p.get("name")).lower()
        ids = {plain(p.get(k)).casefold() for k in ("sku", "productID", "mpn") if plain(p.get(k))}
        p_colour = plain(p.get("color")).casefold()
        id_hit = bool(selectors & ids)
        colour_hit = bool(colour_selectors and p_colour and any(c in p_colour or p_colour in c for c in colour_selectors))
        return (
            20 * id_hit
            + 12 * colour_hit
            + (5 if name and name in title.lower() else 0)
            + 2 * bool(p.get("image"))
            + bool(p.get("offers"))
        )

    prod = max(flat_items, key=rank, default={})
    best_score = rank(prod) if prod else 0
    if best_score >= 12:
        variant_match = "exact"
    elif len(flat_items) > 1 and (selectors or colour_selectors):
        variant_match = "uncertain"
    elif len(flat_items) > 1:
        variant_match = "partial"
    else:
        variant_match = "single"
    offers = prod.get("offers")
    if isinstance(offers, list):
        offers = next((v for v in offers if isinstance(v, dict)), {})
    if not isinstance(offers, dict):
        offers = {}
    price = offers.get("priceSpecification")
    if not isinstance(price, dict):
        price = {}
    props = prod.get("additionalProperty", [])
    if not isinstance(props, list):
        props = [props]
    features = {
        plain(v.get("name")).lower(): v.get("value")
        for v in props
        if isinstance(v, dict)
    }
    info = {
        "title": first(prod.get("name"), title, tags.get("name")),
        "brand": first(prod.get("brand"), tags.get("product:brand"), tags.get("brand")),
        "price": first(
            offers.get("price"),
            price.get("price"),
            tags.get("product:price:amount"),
            tags.get("og:price:amount"),
            tags.get("price"),
        ),
        "currency": first(
            offers.get("priceCurrency"),
            price.get("priceCurrency"),
            tags.get("product:price:currency"),
            tags.get("og:price:currency"),
            tags.get("pricecurrency"),
        ),
        "colour": first(
            prod.get("color"),
            features.get("color"),
            features.get("colour"),
            tags.get("product:color"),
            tags.get("color"),
        ),
        "fabric": first(
            prod.get("material"),
            features.get("fabric"),
            features.get("saree fabric"),
            tags.get("material"),
            tags.get("product:material"),
        ),
        "sku": first(
            prod.get("sku"),
            prod.get("productID"),
            tags.get("product:retailer_item_id"),
            tags.get("sku"),
        ),
        "description": plain(
            prod.get("description")
            or tags.get("og:description")
            or tags.get("description"),
            360,
        ),
    }
    meta.variant_match = variant_match
    candidates = []
    try:
        structured = list(picture_urls(prod.get("image")))
    except RecursionError:
        structured = []
    for photo in (structured + meta.photos + meta.gallery)[:80]:
        try:
            link = normal_url(urljoin(url, photo.strip()))
        except (ValueError, UnicodeError):
            continue
        if link != url and link not in candidates:
            candidates.append(link)
    return {k: v for k, v in info.items() if v}, candidates


def card(url, kind="product"):
    url = public_link(url)
    return {
        "url": url,
        "store": shop_name(url),
        "host": urlsplit(url).hostname,
        "kind": kind,
    }


@dataclass
class Photo:
    raw: bytes
    preview: dict
    sig: object = None
    stem: str = ""


def photograph(raw, stem="", similarity=1.0):
    im, _ = vision.decode(raw)
    thumb = io.BytesIO()
    vision.scaled(im, 410).save(thumb, "JPEG", quality=86)
    return Photo(
        raw,
        {
            "width": im.width,
            "height": im.height,
            "similarity": round(float(similarity), 3),
            "thumb": "data:image/jpeg;base64,"
            + base64.b64encode(thumb.getvalue()).decode(),
        },
        sig=_image_signature(im),
        stem=stem,
    )


@dataclass
class Listing:
    info: dict
    photos: list[Photo]
    note: str = ""
    details: dict = None
    variant_match: str = "single"
    original_url: str = ""


def inspect(url):
    original_url = url.strip()
    url = normal_url(url)
    deadline = time.monotonic() + 24
    final, mime, raw = webfetch.fetch(url, deadline=deadline)
    if mime in IMAGE_TYPES:
        return Listing(card(final, "image"), [photograph(raw)], original_url=original_url)
    from . import providers

    fields, urls, details = providers.parse_with_details(final, raw)
    variant_match = fields.pop("variant_match", "single")
    info = {**card(final), **fields}
    details = {k: v for k, v in details.items() if k not in card(final)}
    photos = []
    used = 0
    # Keep a small selection of genuine photos. Never return remote HTML to the browser.
    for photo_url in urls[:10]:
        if len(photos) >= 5 or time.monotonic() >= deadline or used >= 28 * 1024**2:
            break
        try:
            _, _, image = webfetch.fetch(photo_url, image_only=True, deadline=deadline)
            used += len(image)
            if any(p.raw == image for p in photos):
                continue
            stem = _image_stem(photo_url)
            pic = photograph(image, stem=stem)
            if photos:
                sim = _similarity(photos[0].sig, pic.sig)
                # Reject obvious off-product recommendations unless they share the primary stem.
                if sim < 0.18 and stem != photos[0].stem:
                    continue
                pic.preview["similarity"] = round(sim, 3)
            match = next(
                (
                    i
                    for i, p in enumerate(photos)
                    if p.preview["thumb"] == pic.preview["thumb"]
                    or (stem and p.stem == stem)
                ),
                None,
            )
            if match is None:
                photos.append(pic)
            elif (
                photos[match].preview["width"] * photos[match].preview["height"]
                < pic.preview["width"] * pic.preview["height"]
            ):
                photos[match] = pic
        except (ValueError, OSError):
            continue
    # When a redirect only yields a sign-in page, keep the original link.
    if not photos and re.search(
        r"/(?:ap/)?(?:auth|signin|login|captcha)(?:/|$)", urlsplit(final).path, re.I
    ):
        info = card(url)
    note = ""
    if not photos:
        note = "No usable public photo was found. Upload a saved photo to keep this product link."
    elif variant_match == "uncertain":
        note = "Multiple colour/style variants exist on this page; confirm the selected photo matches your variant."
    return Listing(
        info,
        photos,
        note,
        details or {},
        variant_match=variant_match,
        original_url=original_url,
    )


def analyse(listing, index=0, layout="auto", cloud=False):
    from . import store

    if not 0 <= index < len(listing.photos):
        raise ValueError("Choose an available product photo.")
    item = listing.info
    name = item.get("title") or item["store"] + " saree"
    return store.create(
        listing.photos[index].raw,
        name,
        layout,
        cloud,
        product={**item, "photo_number": index + 1, "source": "link"},
    )


# Keep previews in process only. The chosen image is copied into an ordinary
# project on confirmation. Entries expire even if the user closes the tab.
_LOCK = threading.Lock()
_previews = {}


def forget(token):
    with _LOCK:
        _previews.pop(token, None)


def preview(url):
    try:
        item = inspect(url)
    except Unavailable as e:
        item = Listing(card(url), [], str(e))
    token = secrets.token_urlsafe(24)
    with _LOCK:
        while len(_previews) >= 3:
            del _previews[next(iter(_previews))]
        _previews[token] = (time.monotonic() + 600, item)
    timer = threading.Timer(600, forget, args=(token,))
    timer.daemon = True
    timer.start()
    return {
        "ticket": token,
        "product": {k: v for k, v in item.info.items() if k not in (item.details or {})},
        "details": item.details or {},
        "photos": [p.preview for p in item.photos],
        "notice": item.note,
        "variant_match": item.variant_match,
        "original_url": item.original_url,
        "needs_confirmation": item.variant_match == "uncertain",
    }


def resolve(ticket):
    with _LOCK:
        expires, item = _previews.get(ticket, (0, None))
    if not item or expires <= time.monotonic():
        raise ValueError("This preview expired. Fetch the link again.")
    return item
