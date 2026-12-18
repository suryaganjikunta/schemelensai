"""Offline URL extraction and official-source trust analysis for forwarded messages."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

from app.ai.types import GroundedSchemeContext
from app.verification.enums import UrlTrustStatus
from app.verification.types import UrlFinding

_EXPLICIT_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'\]\)]+")
_BARE_DOMAIN_RE = re.compile(
    r"(?i)(?<![/@\w.-])\b([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]{1,63})*\.(?:gov\.in|nic\.in|in|com|org|net|info|xyz|top|click|tk|ml|ga|cf|gq|buzz|work|loan|win|icu|vip|site|online|ly|co|me|gl|io|app|apk))(?:/[^\s<>\"'\]\)]*)?"
)

_URL_SHORTENER_HOSTS = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "rb.gy",
        "is.gd",
        "cutt.ly",
        "shorturl.at",
        "goo.gl",
        "ow.ly",
        "tiny.cc",
        "rebrand.ly",
    }
)

_UNOFFICIAL_HOSTING_SUFFIXES = (
    "forms.gle",
    "docs.google.com",
    "sites.google.com",
    "blogspot.com",
    "blogspot.in",
    "wordpress.com",
    "wixsite.com",
    "weebly.com",
    "netlify.app",
    "vercel.app",
    "herokuapp.com",
    "pages.dev",
    "ngrok-free.app",
)

_HIGH_RISK_TLDS = frozenset(
    {
        "xyz",
        "top",
        "click",
        "tk",
        "ml",
        "ga",
        "cf",
        "gq",
        "buzz",
        "work",
        "loan",
        "win",
        "icu",
        "vip",
        "site",
        "online",
        "apk",
    }
)

_BRAND_HOST_HINTS = {
    "pmkisan": "pm-kisan",
    "pm-kisan": "pm-kisan",
    "kisan": "pm-kisan",
    "jnanabhumi": "ap-post-matric-scholarship-rtf-mtf",
    "vidyadeevena": "ap-post-matric-scholarship-rtf-mtf",
    "vasathideevena": "ap-post-matric-scholarship-rtf-mtf",
}


def _strip_trailing_punct(raw: str) -> str:
    return raw.rstrip(".,;:!?\"')]>")


def extract_urls(text: str) -> list[str]:
    """Extract unique URLs and bare domain links from message text in order of appearance."""
    seen: dict[str, str] = {}

    for match in _EXPLICIT_URL_RE.finditer(text):
        cleaned = _strip_trailing_punct(match.group(0))
        if cleaned:
            seen.setdefault(cleaned.lower(), cleaned)

    for match in _BARE_DOMAIN_RE.finditer(text):
        cleaned = _strip_trailing_punct(match.group(0))
        if not cleaned:
            continue
        key = cleaned.lower()
        if any(existing == key or key in existing for existing in seen):
            continue
        seen.setdefault(key, cleaned)

    return list(seen.values())


def _normalize_url_for_parse(raw_url: str) -> str:
    lowered = raw_url.lower()
    if lowered.startswith(("http://", "https://")):
        return raw_url
    return f"https://{raw_url}"


_UMBRELLA_GOV_HOSTS = frozenset({"ap.gov.in", "gov.in", "nic.in", "india.gov.in"})


def _host_matches_official(host: str, official_host: str) -> bool:
    if host == official_host:
        return True
    if official_host in _UMBRELLA_GOV_HOSTS:
        return False
    return host.endswith(f".{official_host}")


def _is_official_indian_gov_host(host: str) -> bool:
    return host.endswith(".gov.in") or host.endswith(".nic.in")


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _official_hosts_for_scheme(ctx: GroundedSchemeContext) -> tuple[set[str], str | None]:
    hosts: set[str] = set()
    primary_url = ctx.official_url
    for raw in [ctx.official_url, *(src.url for src in ctx.sources)]:
        if not raw:
            continue
        host = (urlparse(raw).hostname or "").lower().removeprefix("www.")
        if host:
            hosts.add(host)
    return hosts, primary_url


def _official_entries_for_scheme(ctx: GroundedSchemeContext) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for raw in [ctx.official_url, *(src.url for src in ctx.sources)]:
        if not raw:
            continue
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        path = parsed.path.rstrip("/").lower()
        if host:
            entries.append((host, path))
    return entries


def find_schemes_from_urls(
    urls: list[str],
    all_schemes: list[GroundedSchemeContext],
) -> list[GroundedSchemeContext]:
    """Identify DB schemes referenced either by exact official host or spoofed brand tokens in URLs."""
    matched: dict[str, GroundedSchemeContext] = {}
    by_slug = {ctx.slug: ctx for ctx in all_schemes}

    host_scheme_counts: dict[str, int] = {}
    for ctx in all_schemes:
        official_hosts, _ = _official_hosts_for_scheme(ctx)
        for off_host in official_hosts:
            host_scheme_counts[off_host] = host_scheme_counts.get(off_host, 0) + 1

    for raw_url in urls:
        parsed = urlparse(_normalize_url_for_parse(raw_url))
        host = (parsed.hostname or "").lower().removeprefix("www.")
        req_path = parsed.path.rstrip("/").lower()
        if not host:
            continue

        for ctx in all_schemes:
            for off_host, off_path in _official_entries_for_scheme(ctx):
                if not _host_matches_official(host, off_host):
                    continue
                is_shared_host = host_scheme_counts.get(off_host, 0) > 1 or off_host in _UMBRELLA_GOV_HOSTS
                if not is_shared_host:
                    matched[ctx.slug] = ctx
                    break
                if off_path and off_path != "/" and req_path.startswith(off_path):
                    matched[ctx.slug] = ctx
                    break

        combined_host_path = f"{host}{parsed.path.lower()}"
        for token, target_slug in _BRAND_HOST_HINTS.items():
            if token in combined_host_path and target_slug in by_slug:
                matched[target_slug] = by_slug[target_slug]

    return sorted(matched.values(), key=lambda c: c.slug)


def analyze_urls(
    raw_urls: list[str],
    matched_schemes: tuple[GroundedSchemeContext, ...],
    all_schemes: list[GroundedSchemeContext],
) -> tuple[UrlFinding, ...]:
    """Classify extracted URLs against official scheme portals and phishing/scam heuristics."""
    findings: list[UrlFinding] = []
    search_pool = list(matched_schemes) if matched_schemes else all_schemes

    for raw_url in raw_urls:
        parsed = urlparse(_normalize_url_for_parse(raw_url))
        host = (parsed.hostname or "").lower().removeprefix("www.")
        path_lower = parsed.path.lower()

        if not host:
            findings.append(
                UrlFinding(
                    url=raw_url,
                    host="",
                    status=UrlTrustStatus.SUSPICIOUS_DOMAIN,
                    matched_scheme_slug=None,
                    official_url=None,
                    reason="Malformed link without a verifiable domain name.",
                    is_suspicious=True,
                )
            )
            continue

        # 1. Exact match against registered DB scheme official hosts.
        matched_official_scheme: GroundedSchemeContext | None = None
        for ctx in search_pool:
            official_hosts, _ = _official_hosts_for_scheme(ctx)
            if any(_host_matches_official(host, off) for off in official_hosts):
                matched_official_scheme = ctx
                break

        if matched_official_scheme is not None:
            findings.append(
                UrlFinding(
                    url=raw_url,
                    host=host,
                    status=UrlTrustStatus.OFFICIAL_MATCHED,
                    matched_scheme_slug=matched_official_scheme.slug,
                    official_url=matched_official_scheme.official_url,
                    reason=(
                        f"Domain '{host}' matches verified official source for "
                        f"'{matched_official_scheme.name_en}'."
                    ),
                    is_suspicious=False,
                )
            )
            continue

        # 2. High-risk / scam / lookalike patterns.
        has_userinfo = "@" in (parsed.netloc or "")
        tld = host.rsplit(".", 1)[-1] if "." in host else ""
        is_spoofed_gov = (".gov.in." in host or ".nic.in." in host or "gov-in" in host) and not _is_official_indian_gov_host(host)
        is_unofficial_builder = any(
            host == suffix or host.endswith(f".{suffix}")
            for suffix in _UNOFFICIAL_HOSTING_SUFFIXES
        )
        matched_brand_slug: str | None = None
        for token, target_slug in _BRAND_HOST_HINTS.items():
            if token in host:
                matched_brand_slug = target_slug
                break
        is_lookalike_brand = matched_brand_slug is not None and not _is_official_indian_gov_host(host)

        if path_lower.endswith(".apk") or tld == "apk":
            findings.append(
                UrlFinding(
                    url=raw_url,
                    host=host,
                    status=UrlTrustStatus.SUSPICIOUS_DOMAIN,
                    matched_scheme_slug=matched_brand_slug,
                    official_url=None,
                    reason="Points to an Android APK file download; government schemes do not distribute benefits via forwarded APK links.",
                    is_suspicious=True,
                )
            )
            continue

        if has_userinfo or _is_ip_literal(host) or "xn--" in host or is_spoofed_gov or is_lookalike_brand or is_unofficial_builder or tld in _HIGH_RISK_TLDS:
            reasons: list[str] = []
            if is_spoofed_gov:
                reasons.append("embeds '.gov.in'/'.nic.in' inside a non-government domain")
            if is_lookalike_brand:
                reasons.append("uses a government scheme name on an unofficial domain")
            if is_unofficial_builder:
                reasons.append("uses a free form or user-hosted web builder instead of an official .gov.in portal")
            if tld in _HIGH_RISK_TLDS:
                reasons.append(f"uses high-risk TLD '.{tld}'")
            if _is_ip_literal(host):
                reasons.append("uses a raw IP address instead of an official domain")
            if "xn--" in host:
                reasons.append("uses punycode/IDN encoding which can disguise lookalike domains")
            if has_userinfo:
                reasons.append("contains '@' userinfo obfuscation in the URL")

            findings.append(
                UrlFinding(
                    url=raw_url,
                    host=host,
                    status=UrlTrustStatus.SUSPICIOUS_DOMAIN,
                    matched_scheme_slug=matched_brand_slug,
                    official_url=None,
                    reason=f"Suspicious unofficial domain '{host}': {', '.join(reasons)}.",
                    is_suspicious=True,
                )
            )
            continue

        # 3. URL shorteners conceal the real destination.
        if host in _URL_SHORTENER_HOSTS:
            findings.append(
                UrlFinding(
                    url=raw_url,
                    host=host,
                    status=UrlTrustStatus.URL_SHORTENER,
                    matched_scheme_slug=None,
                    official_url=None,
                    reason=f"Shortened link '{host}' hides the true destination domain.",
                    is_suspicious=True,
                )
            )
            continue

        # 4. Official Indian government domain not tied directly to the matched scheme.
        if _is_official_indian_gov_host(host):
            findings.append(
                UrlFinding(
                    url=raw_url,
                    host=host,
                    status=UrlTrustStatus.OFFICIAL_GOV_DOMAIN,
                    matched_scheme_slug=None,
                    official_url=raw_url,
                    reason=f"Domain '{host}' is an official Indian government (.gov.in/.nic.in) domain.",
                    is_suspicious=False,
                )
            )
            continue

        # 5. Unverified external domain.
        findings.append(
            UrlFinding(
                url=raw_url,
                host=host,
                status=UrlTrustStatus.UNVERIFIED_EXTERNAL,
                matched_scheme_slug=None,
                official_url=None,
                reason=f"External domain '{host}' is not an official .gov.in/.nic.in portal or verified source.",
                is_suspicious=True,
            )
        )

    return tuple(findings)
