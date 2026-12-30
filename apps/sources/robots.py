"""Rispetto di robots.txt secondo RFC 9309, con cache di 24 ore per host."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from django.conf import settings
from django.utils import timezone

from .http import FetchError, safe_get
from .models import RobotsCache

CACHE_TTL = timedelta(hours=24)


def _parser_for(body: str) -> RobotFileParser:
    rp = RobotFileParser()
    # urlparse elimina il punto interrogativo finale.
    # /r? vieta /r?id=… ma non /rss. Conserva il separatore della query.
    suffix = "AINEWS_EMPTY_QUERY"
    lines = []
    for line in body.splitlines():
        rule = line.partition("#")[0].strip()
        if rule.lower().startswith(("allow:", "disallow:")) and rule.endswith("?"):
            rule += suffix
        lines.append(rule)
    rp.parse(lines)
    entries = rp.entries + ([rp.default_entry] if rp.default_entry else [])
    for entry in entries:
        for parsed in entry.rulelines:
            if parsed.path.endswith("%3F" + suffix):
                parsed.path = parsed.path.removesuffix(suffix)
    return rp


def is_allowed(url: str, *, transport=None, resolver=None) -> tuple[bool, str]:
    """Restituisce (consentito, spiegazione)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    now = timezone.now()
    cached = RobotsCache.objects.filter(host=host).first()
    if cached is None or now - cached.fetched_at > CACHE_TTL:
        if host == "news.ycombinator.com":
            from .ingest import wait_for_host

            wait_for_host(host, 30)
        robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
        kwargs = {"allowed_hosts": {host}, "max_bytes": 512 * 1024, "accept": "text/plain, */*;q=0.1"}
        if transport is not None:
            kwargs["transport"] = transport
        if resolver is not None:
            kwargs["resolver"] = resolver
        try:
            res = safe_get(robots_url, **kwargs)
            status, body = res.status, res.body.decode("utf-8", errors="replace")
        except FetchError as exc:
            # RFC 9309 §2.3.1: 4xx = «non disponibile» (accesso consentito); 5xx o rete = «irraggiungibile» (vietato).
            status = exc.status or 599
            body = ""
        cached, _ = RobotsCache.objects.update_or_create(
            host=host, defaults={"fetched_at": now, "status": status, "body": body[:200_000]}
        )
    if 400 <= cached.status < 500:
        return True, f"robots.txt assente ({cached.status}): accesso consentito"
    if cached.status >= 500:
        return False, f"robots.txt irraggiungibile ({cached.status}): accesso sospeso per prudenza"
    agent = settings.AINEWS["USER_AGENT"].split("/")[0]
    allowed = _parser_for(cached.body).can_fetch(agent, url)
    return allowed, "consentito da robots.txt" if allowed else "vietato da robots.txt"
