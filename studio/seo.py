"""Phase 11: Local SEO — sitemap.xml, robots.txt, JSON-LD, 7-language metadata, and SEO audit."""

from __future__ import annotations

from xml.sax.saxutils import escape

from . import saree_library

LOCALES: dict[str, dict] = {
    "en": {"code": "en", "name": "English", "title": "Dhaaga — AI Saree Studio & 3D Virtual Try-On", "tagline": "Authentic Indian saree draping, colour preservation, and 3D preview."},
    "hi": {"code": "hi", "name": "हिन्दी", "title": "धागा — एआई साड़ी स्टूडियो और 3D वर्चुअल ट्राई-ऑन", "tagline": "भारतीय साड़ी ड्रेपिंग और सटीक रंग पूर्वावलोकन।"},
    "ta": {"code": "ta", "name": "தமிழ்", "title": "தாகா — AI சேலை ஸ்டுடியோ & 3D மெய்நிகர் முயற்சி", "tagline": "பாரம்பரிய இந்திய சேலை உடுத்தும் முறை மற்றும் வண்ணத் துல்லியம்."},
    "te": {"code": "te", "name": "తెలుగు", "title": "ధాగా — AI చీర స్టూడియో & 3D వర్చువల్ ట్రై-ఆన్", "tagline": "భారతీయ చీర డ్రేపింగ్ మరియు అసలైన రంగుల ప్రివ్యూ."},
    "kn": {"code": "kn", "name": "ಕನ್ನಡ", "title": "ಧಾಗಾ — AI ಸೀರೆ ಸ್ಟುಡಿಯೋ ಮತ್ತು 3D ವರ್ಚುವಲ್ ಟ್ರೈ-ಆನ್", "tagline": "ಭಾರತೀಯ ಸೀರೆ ಉಡುವ ಶೈಲಿ ಮತ್ತು ನಿಖರ ಬಣ್ಣದ ಪೂರ್ವವೀಕ್ಷಣೆ."},
    "bn": {"code": "bn", "name": "বাংলা", "title": "ধাগা — AI শাড়ি স্টুডিও এবং 3D ভার্চুয়াল ট্রাই-অন", "tagline": "ভারতীয় শাড়ি ড্রেপিং এবং আসল রঙের প্রিভিউ।"},
    "mr": {"code": "mr", "name": "मराठी", "title": "धागा — AI साडी स्टुडिओ आणि 3D व्हर्च्युअल ट्राय-ऑन", "tagline": "पारंपारिक भारतीय साडी नेसण्याच्या पद्धती आणि अचूक रंग."},
}


def build_robots_txt(base_url: str = "http://127.0.0.1:8000") -> str:
    base = base_url.rstrip("/")
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )


def build_sitemap_xml(base_url: str = "http://127.0.0.1:8000") -> str:
    base = base_url.rstrip("/")
    urls = [f"{base}/"]
    for v in saree_library.VARIETIES:
        urls.append(f"{base}/sarees/{v['id']}")
    for loc in LOCALES:
        urls.append(f"{base}/?lang={loc}")
    rows = "\n".join(f"  <url><loc>{escape(u)}</loc></url>" for u in urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{rows}\n"
        "</urlset>\n"
    )


def generate_product_seo(doc: dict, base_url: str = "http://127.0.0.1:8000") -> dict:
    base = base_url.rstrip("/")
    name = (doc.get("name") or "Indian Saree").strip()
    fabric = (doc.get("fabric") or "Handloom").strip()
    colour = (doc.get("colour") or "").strip()
    title = f"{name} — {fabric} Saree | Dhaaga Studio"[:65]
    desc = f"Explore {name} ({fabric}) with authentic colour preservation, component inspection, and 3D draping in Dhaaga Studio."[:160]
    canonical = f"{base}/?photo={doc.get('id', '')}"
    product_ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": name,
        "material": fabric,
        "color": colour or None,
        "url": doc.get("source_url") or doc.get("url") or canonical,
    }
    org_ld = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "Dhaaga Saree Studio",
        "url": base,
    }
    website_ld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "Dhaaga Saree Studio",
        "url": base,
    }
    return {
        "title": title,
        "meta_description": desc,
        "canonical": canonical,
        "hreflang": [{"lang": code, "href": f"{base}/?lang={code}"} for code in LOCALES],
        "json_ld": [product_ld, org_ld, website_ld],
    }


def seo_audit(base_url: str = "http://127.0.0.1:8000") -> dict:
    return {
        "status": "local_ready",
        "published": False,
        "sitemap_url_count": 1 + len(saree_library.VARIETIES) + len(LOCALES),
        "robots_txt": True,
        "locales_count": len(LOCALES),
        "locales": list(LOCALES.keys()),
        "schema_types": ["Product", "Organization", "WebSite"],
        "traffic_metrics": None,
        "note": "Local SEO readiness only; not published externally and no traffic metrics fabricated.",
    }
