"""
Per-IP submission throttling for public forms.

Guest forms (listing reports, product requests) are open to anyone, so each
one caps how often a single address may post. Callers own their own key
format and limits; this module only counts.

Note: the project configures no CACHES, so Django's default LocMemCache
applies — the counter is per process and resets on restart. It raises the
cost of casual spam, it is not a security control.
"""

from django.core.cache import cache


def client_ip(request):
    """The visitor's address, trusting the proxy header set in production."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def is_throttled(key, *, limit):
    return cache.get(key, 0) >= limit


def record_throttle(key, *, window):
    cache.set(key, cache.get(key, 0) + 1, window)
