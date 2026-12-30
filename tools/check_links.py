"""Run real public-link checks and write an honest store compatibility report.

Usage:
    python tools/check_links.py --file links.txt --out docs/compatibility-report.md

links.txt contains one public HTTPS product URL per line (# comments allowed).
No credentials, cookies, CAPTCHA bypasses or guessed URLs are used.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import products, providers, webfetch

ROOT = Path(__file__).resolve().parents[1]


def check(url):
    try:
        webfetch.normal_url(url)
        listing = products.inspect(url)
        status = "ok" if listing.photos else "no_photos"
        return {
            "url": url,
            "store": listing.info.get("store", "Other"),
            "status": status,
            "photos": len(listing.photos),
            "fields": sorted(k for k in listing.info if k not in {"url", "host", "kind", "store"}),
            "note": listing.note,
        }
    except (ValueError, OSError, webfetch.Unavailable) as exc:
        return {
            "url": url,
            "store": webfetch.shop_name(url) if url.startswith("https://") else "invalid",
            "status": "blocked" if "sign-in" in str(exc).lower() or "restrict" in str(exc).lower() else "error",
            "photos": 0,
            "fields": [],
            "note": str(exc),
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="*", help="Public HTTPS product URLs to test")
    parser.add_argument("--file", help="Text file of URLs, one per line")
    parser.add_argument("--out", default=str(ROOT / "docs" / "compatibility-report.md"))
    parser.add_argument("--json", default=str(ROOT / "docs" / "compatibility-results.json"))
    args = parser.parse_args()
    urls = list(args.urls)
    if args.file:
        urls += [line.strip() for line in Path(args.file).read_text(encoding="utf8").splitlines() if line.strip() and not line.startswith("#")]
    results = [check(url) for url in urls]
    grouped = {}
    for row in results:
        if row["status"] in {"error", "blocked"} and row["store"] == "invalid":
            continue
        grouped.setdefault(row["store"], []).append(row)
    report = providers.compatibility_report(grouped)
    json_out = Path(args.json)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps({"results": grouped, "rows": results}, indent=2), encoding="utf8")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Public shopping-site compatibility",
        "",
        "Generated " + datetime.now(timezone.utc).isoformat() + ".",
        "Live checks: " + str(len(results)) + ". No credentials, cookies or access-restriction bypasses were used.",
        "",
        "| Store | Support | Live checks | Notes |",
        "| --- | --- | --- | --- |",
    ]
    for row in report:
        lines.append(f"| {row['store']} | {row['support']} | {len(grouped.get(row['store'], []))} | {row['notes']} |")
    lines += ["", "## Check details", ""]
    if not results:
        lines.append("No URLs were supplied. Run with `--file links.txt` to record live checks.")
    for row in results:
        lines.append(f"- `{row['url']}` — {row['status']}, {row['photos']} images, {', '.join(row['fields']) or 'no fields'}" + (f" ({row['note']})" if row["note"] else ""))
    out.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(json.dumps({"checked": len(results), "report": str(out)}, indent=2))


if __name__ == "__main__":
    main()
