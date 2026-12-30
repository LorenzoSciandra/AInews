"""Verifica periodica della raggiungibilità dei link della biblioteca."""

from urllib.parse import urlsplit

from django.utils import timezone

from apps.sources.http import FetchError, safe_get

from .models import Resource


def check_resource(resource: Resource, **kwargs) -> str:
    url = resource.url
    host = (urlsplit(url).hostname or "").lower()
    try:
        res = safe_get(
            url,
            allowed_hosts={host, "www." + host, host.removeprefix("www.")},
            max_bytes=3 * 1024 * 1024,
            accept="text/html, */*;q=0.5",
            **kwargs,
        )
        status = f"ok ({res.status})"
    except FetchError as exc:
        status = f"errore: {exc}"[:60]
    resource.last_checked_at = timezone.now()
    resource.last_check_status = status
    resource.save(update_fields=["last_checked_at", "last_check_status"])
    return status


def check_all() -> dict:
    results = {}
    for res in Resource.objects.all():
        results[res.slug] = check_resource(res)
    return results
