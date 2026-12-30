"""Registry of public shopping-site providers and an honest compatibility report."""

import json
from pathlib import Path

from .. import webfetch
from .base import Provider
from .stores import PROVIDERS

GENERIC = Provider()
GENERIC.status = "generic (live unverified)"
RESULTS_FILE = Path(__file__).resolve().parents[2] / "docs" / "compatibility-results.json"


def provider_for(url):
    host = (webfetch.urlsplit(url).hostname or "").lower()
    for provider in PROVIDERS:
        if any(webfetch.belongs(host, domain) for domain in provider.domains):
            return provider
    return GENERIC


def parse_with_details(url, body):
    return provider_for(url).parse(url, body)


def parse_page(url, body):
    info, candidates, _ = parse_with_details(url, body)
    return info, candidates


def compatibility_report(results=None):
    """Provider status; live_tested only becomes true after real URL checks."""
    if results is None and RESULTS_FILE.is_file():
        try:
            data = json.loads(RESULTS_FILE.read_text(encoding="utf8"))
            results = data.get("results", data) if isinstance(data, dict) else {}
        except (ValueError, OSError):
            results = {}
    results = results or {}
    rows = []
    for p in list(PROVIDERS) + [GENERIC]:
        store = p.name if p.domains else "Other public saree websites"
        checks = results.get(store, [])
        if not checks:
            support = p.status
        else:
            ok = sum(1 for c in checks if c.get("photos", 0) > 0)
            blocked = sum(1 for c in checks if c.get("status") == "blocked")
            support = (
                "tested (working)"
                if ok == len(checks)
                else "partially supported"
                if ok
                else "blocked / unsupported"
                if blocked
                else "no usable photos"
            )
        rows.append(
            {
                "store": store,
                "domains": list(p.domains),
                "support": support,
                "live_tested": bool(checks),
                "checks": len(checks),
                "notes": "Public HTML / JSON-LD / Open Graph extraction; sign-in and CAPTCHA pages are rejected.",
            }
        )
    return rows
