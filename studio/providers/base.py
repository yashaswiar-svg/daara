"""Generic public product-page parsing and honest seller-metadata enrichment."""

import re

from .. import products
from ..webfetch import public_link

PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
LENGTH = re.compile(
    r"(?:saree\s+)?length[^0-9]{0,20}(\d+(?:\.\d+)?)\s*(m|met(?:re|er)s?|yards?|inches?|cm)\b",
    re.I,
)
WIDTH = re.compile(
    r"(?:saree\s+)?width[^0-9]{0,20}(\d+(?:\.\d+)?)\s*(m|met(?:re|er)s?|yards?|inches?|cm)\b",
    re.I,
)
BLOUSE = re.compile(
    r"(?:blouse[^.]{0,80}|[^.]{0,60}\bblouse\s+piece)",
    re.I,
)
PRICE_TEXT = re.compile(r"\d+(?:[.,]\d{1,2})?")


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        match = PRICE_TEXT.search(value.replace(",", ""))
        if match:
            return float(match.group())
    return None


def money(info, *values):
    for value in values:
        n = number(value)
        if n is not None and n > 0:
            return n
    return None


def clean_list(value, limit=12):
    if not isinstance(value, (list, tuple, set)):
        value = [value]
    out = []
    for row in value[:limit]:
        text = products.plain(row, 80)
        for part in re.split(r"[,/;|]", text):
            part = " ".join(part.split())
            if part and part.casefold() not in [x.casefold() for x in out]:
                out.append(part)
    return out[:limit]


UNITS = {
    "m": 1,
    "meter": 1,
    "meters": 1,
    "metre": 1,
    "metres": 1,
    "yard": 0.9144,
    "yards": 0.9144,
    "inch": 0.0254,
    "inches": 0.0254,
    "cm": 0.01,
}
BARE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(m|met(?:re|er)s?|yards?|inches?|cm)\b", re.I)


def measure(value, pattern, bare=True):
    text = value or ""
    match = pattern.search(text)
    if not match and bare:
        match = BARE.search(text)
    if not match:
        return None
    amount, unit = float(match.group(1)), match.group(2).lower()
    return round(amount * UNITS[unit], 3)


def normalise_length(value):
    return measure(value, LENGTH)


def normalise_width(value):
    return measure(value, WIDTH)


def variant_rows(meta):
    rows = []
    for item in meta.items:
        variants = item.get("hasVariant")
        if not isinstance(variants, list):
            continue
        for row in variants[:24]:
            if not isinstance(row, dict):
                continue
            colour = products.first(row.get("color"))
            sku = products.first(row.get("sku"), row.get("productID"))
            photos = list(products.picture_urls(row.get("image")))[:3]
            if colour or sku or photos:
                rows.append(
                    {k: v for k, v in {"colour": colour, "sku": sku, "image": photos[0] if photos else ""}.items() if v}
                )
    return rows[:20]


class Provider:
    """Base provider; subclasses only refine host matching and gallery hints."""

    name = "Generic"
    domains = ()
    gallery_hint = ""
    extra_meta = ()
    status = "generic"

    def metadata(self):
        return products.Metadata(self.gallery_hint, self.extra_meta)

    def parse(self, url, body):
        """Return (enriched info, photo candidates, extra detail fields)."""
        meta = self.metadata()
        try:
            meta.feed(body.decode("utf8", "replace"))
            meta.close()
        except (ValueError, AssertionError, RecursionError) as e:
            raise products.Unavailable("The store returned an unreadable product page.") from e
        base, candidates = products.base_fields(meta, url)
        enriched = dict(base)
        enrich(enriched, meta, url)
        details = {k: v for k, v in enriched.items() if k not in base}
        return {**base, **details}, candidates, details


def enrich(info, meta, url):
    """Add only metadata actually present in the store's own structured data."""
    prod = {}
    for item in meta.items:
        if item.get("name") == info.get("title") or item.get("sku") == info.get("sku"):
            prod = item
            break
    tags = meta.tags
    offers = prod.get("offers")
    if isinstance(offers, list):
        offers = next((v for v in offers if isinstance(v, dict)), {})
    if not isinstance(offers, dict):
        offers = {}
    spec = offers.get("priceSpecification")
    if not isinstance(spec, dict):
        spec = {}
    props = prod.get("additionalProperty", [])
    if not isinstance(props, list):
        props = [props]
    features = {
        products.plain(v.get("name")).lower(): products.plain(v.get("value"), 360)
        for v in props
        if isinstance(v, dict)
    }
    description = products.plain(
        prod.get("description") or tags.get("og:description") or tags.get("description"),
        1200,
    )

    price = money(
        info.get("price"),
        offers.get("price"),
        spec.get("price"),
        tags.get("product:price:amount"),
        tags.get("og:price:amount"),
        tags.get("price"),
    )
    mrp = money(
        offers.get("originalPrice"),
        offers.get("listPrice"),
        offers.get("highPrice"),
        spec.get("highPrice"),
        spec.get("maxPrice"),
        tags.get("product:original_price:amount"),
        tags.get("product:list_price:amount"),
    )
    if mrp is None and description:
        mrp_text = re.search(r"\b(?:mrp|original price|list price)\s*[₹$]?\s*(\d+(?:[.,]\d+)?)", description, re.I)
        if mrp_text:
            mrp = money(mrp_text.group(1))
    if price is not None:
        info["price_value"] = price
    if mrp is not None and (price is None or mrp > price):
        info["mrp"] = mrp
        if price is not None:
            info["discount_percent"] = round((mrp - price) / mrp * 100)
            info["discount"] = round(mrp - price, 2)

    rating = prod.get("aggregateRating")
    if not isinstance(rating, dict):
        rating = {}
    value = number(rating.get("ratingValue") or tags.get("product:rating") or tags.get("rating"))
    if value is not None and 0 <= value <= 5:
        info["rating"] = round(value, 1)
    reviews = number(rating.get("reviewCount") or rating.get("ratingCount"))
    if reviews is not None and reviews >= 0:
        info["review_count"] = int(reviews)

    availability = products.plain(offers.get("availability"), 80)
    if availability:
        info["availability"] = availability.rsplit("/", 1)[-1]

    colours = clean_list(
        [
            prod.get("color"),
            features.get("color"),
            features.get("colour"),
            tags.get("product:color"),
            tags.get("color"),
            tags.get("og:color"),
        ]
    )
    variants = variant_rows(meta)
    if variants:
        info["variants"] = variants
        for row in variants:
            if row.get("colour"):
                colours.append(row["colour"])
    colours = list(dict.fromkeys(colours))[:12]
    if colours:
        info["colours"] = colours

    pattern = products.first(
        prod.get("pattern"), features.get("pattern"), features.get("design"), tags.get("pattern")
    )
    if pattern:
        info["pattern"] = pattern
    weave = products.first(features.get("weave"), features.get("weaving technique"))
    if weave:
        info["weave"] = weave
    length = normalise_length(
        " ".join(
            filter(
                None,
                [
                    features.get("saree length"),
                    features.get("length"),
                    description,
                ],
            )
        )
    )
    if length and 1 <= length <= 12:
        info["saree_length_m"] = length
    width = normalise_width(
        " ".join(
            filter(
                None,
                [features.get("saree width"), features.get("width"), description],
            )
        )
    )
    if width and 0.3 <= width <= 3:
        info["saree_width_m"] = width
    blouse = products.first(features.get("blouse"), features.get("blouse piece"))
    if not blouse and description:
        match = BLOUSE.search(description)
        if match:
            blouse = " ".join(match.group().split())[:160]
    if blouse:
        info["blouse"] = blouse
    occasion = products.first(features.get("occasion"), tags.get("occasion"))
    if occasion:
        info["occasion"] = occasion
    care = products.first(features.get("care"), features.get("wash care"), features.get("fabric care"))
    if care:
        info["care"] = care
    if description and not info.get("description"):
        info["description"] = description
    info.setdefault("url", public_link(url))
    info["metadata_source"] = "Seller / public product page"
