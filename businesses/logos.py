"""
Logo strips built from the registry: which businesses may front the site as a
logo, in what order, and how fast a marquee of them should run.

Kept out of views and templates so the homepage slider, a future logo wall and
any export share one rule for "a business we can show as a logo".
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional, Sequence

# Most logos we ever query; a marquee cannot show more than a handful anyway.
MAX_LOGOS = 30

# Repeat the sequence until the track has at least this many tiles, so the
# strip still fills a wide screen when only a few businesses have logos.
MIN_TRACK_ITEMS = 16

# Marquee speed: seconds one tile takes to cross its own width, clamped so a
# short strip does not sprint and a long one does not crawl.
SECONDS_PER_ITEM = 3.5
MIN_DURATION_SECONDS = 24.0
MAX_DURATION_SECONDS = 90.0


@dataclass(frozen=True)
class LogoStrip:
    """One marquee group, rendered twice by the template for a seamless loop."""

    items: Sequence  # Business instances, in display order (may repeat)
    business_count: int
    duration_seconds: float

    @property
    def duration_css(self) -> str:
        return f"{self.duration_seconds:g}s"


def businesses_with_logos(*, limit: int = MAX_LOGOS):
    """Public-facing businesses that have a logo uploaded."""
    from .models import Business

    return list(
        Business.objects.visible_in_search()
        .with_logo()
        .exclude(slug="")
        .select_related("logo")
        .order_by("name")[:limit]
    )


def logo_strip(
    *,
    limit: int = MAX_LOGOS,
    rng: Optional[random.Random] = None,
) -> Optional[LogoStrip]:
    """
    Build the homepage logo strip, or None when no business has a logo.

    The order is fixed for the whole request — only the company it starts on is
    random — so visitors do not all meet the same logos first, while the
    sequence never reshuffles mid-animation.
    """
    businesses = businesses_with_logos(limit=limit)
    if not businesses:
        return None

    picker = rng or random
    offset = picker.randrange(len(businesses))
    sequence = businesses[offset:] + businesses[:offset]

    repeats = max(1, -(-MIN_TRACK_ITEMS // len(sequence)))
    items = list(sequence) * repeats

    duration = min(
        max(len(items) * SECONDS_PER_ITEM, MIN_DURATION_SECONDS),
        MAX_DURATION_SECONDS,
    )
    return LogoStrip(
        items=items,
        business_count=len(businesses),
        duration_seconds=duration,
    )
