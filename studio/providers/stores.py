"""Per-store provider classes built on the shared generic extractor.

Each provider only supplies host matching and store-specific public markup hints.
No provider bypasses sign-in, CAPTCHA or access restrictions.
"""

from .base import Provider


class Myntra(Provider):
    name = "Myntra"
    domains = ("myntra.com", "myntassets.com", "myntr.it")
    gallery_hint = r"product|saree|gallery|landingimage"
    extra_meta = ("myntra:color", "myntra:fabric")
    status = "generic (live unverified)"


class Amazon(Provider):
    name = "Amazon"
    domains = (
        "amazon.in",
        "amazon.com",
        "amzn.in",
        "amzn.to",
        "a.co",
        "media-amazon.com",
        "ssl-images-amazon.com",
    )
    gallery_hint = r"landingimage|colorimages|product|saree|sari|pdp"
    extra_meta = ("product:original_price:amount",)
    status = "generic (live unverified)"


class Flipkart(Provider):
    name = "Flipkart"
    domains = ("flipkart.com", "flipkart.in", "fkrt.it", "flixcart.com")
    gallery_hint = r"product|saree|sari|gallery|image"
    extra_meta = ("flipkart:mrp",)
    status = "generic (live unverified)"


class Meesho(Provider):
    name = "Meesho"
    domains = ("meesho.com", "meesho.in", "meeshocdn.com")
    gallery_hint = r"product|saree|sari|gallery"
    status = "generic (live unverified)"


class Ajio(Provider):
    name = "AJIO"
    domains = ("ajio.com", "ajio.in", "ajio.media")
    gallery_hint = r"product|saree|sari|gallery|landingimage"
    status = "generic (live unverified)"


class TataCLiQ(Provider):
    name = "Tata CLiQ"
    domains = ("tatacliq.com", "tatacliqassets.com")
    gallery_hint = r"product|saree|sari|gallery|image"
    status = "generic (live unverified)"


class NykaaFashion(Provider):
    name = "Nykaa Fashion"
    domains = ("nykaafashion.com", "nykaa.com", "nykaaimages.com")
    gallery_hint = r"product|saree|sari|gallery|image"
    status = "generic (live unverified)"


class Nalli(Provider):
    name = "Nalli"
    domains = ("nalli.com",)
    gallery_hint = r"product|saree|sari|gallery|image"
    status = "generic (live unverified)"


class KalyanSilks(Provider):
    name = "Kalyan Silks"
    domains = ("kalyansilks.com",)
    gallery_hint = r"product|saree|sari|gallery|image"
    status = "generic (live unverified)"


class Pothys(Provider):
    name = "Pothys"
    domains = ("pothys.com",)
    gallery_hint = r"product|saree|sari|gallery|image"
    status = "generic (live unverified)"


PROVIDERS = (
    Myntra(),
    Amazon(),
    Flipkart(),
    Meesho(),
    Ajio(),
    TataCLiQ(),
    NykaaFashion(),
    Nalli(),
    KalyanSilks(),
    Pothys(),
)
