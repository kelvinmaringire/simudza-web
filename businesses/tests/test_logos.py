import random
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from wagtail.images import get_image_model

from businesses.logos import (
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    MIN_TRACK_ITEMS,
    businesses_with_logos,
    logo_strip,
)
from businesses.models import Business
from businesses.verification.levels import LifecycleStatus


def _image(title):
    return get_image_model().objects.create(
        title=title,
        file=f"original_images/{title.lower().replace(' ', '-')}.png",
        width=200,
        height=80,
    )


def _business(name, *, logo=True, **kwargs):
    fields = {
        "name": name,
        "slug": name.lower().replace(" ", "-"),
        "verified_at": timezone.now(),
    }
    fields.update(kwargs)
    if logo:
        fields["logo"] = _image(name)
    return Business.objects.create(**fields)


class BusinessesWithLogosTests(TestCase):
    def test_only_businesses_with_an_uploaded_logo(self):
        with_logo = _business("Alpha Foods")
        _business("Beta Mills", logo=False)

        self.assertEqual(businesses_with_logos(), [with_logo])

    def test_listings_hidden_from_search_are_excluded(self):
        shown = _business("Alpha Foods")
        _business("Stale Co", verified_at=timezone.now() - timedelta(days=400))
        _business("Offline Co", is_active=False)
        _business("Closed Co", lifecycle_status=LifecycleStatus.DISCONTINUED)

        self.assertEqual(businesses_with_logos(), [shown])

    def test_limit_caps_the_query(self):
        for index in range(4):
            _business(f"Co {index}")

        self.assertEqual(len(businesses_with_logos(limit=2)), 2)


class LogoStripTests(TestCase):
    def test_no_strip_when_nothing_has_a_logo(self):
        _business("Beta Mills", logo=False)

        self.assertIsNone(logo_strip())

    def test_start_is_random_but_the_sequence_keeps_its_order(self):
        names = ["Alpha", "Beta", "Gamma", "Delta"]
        for name in names:
            _business(name)
        alphabetical = ["Alpha", "Beta", "Delta", "Gamma"]

        starts = set()
        for seed in range(12):
            strip = logo_strip(rng=random.Random(seed))
            group = [b.name for b in strip.items[: strip.business_count]]
            starts.add(group[0])
            # Every group is a rotation of the same order, never a reshuffle.
            offset = alphabetical.index(group[0])
            self.assertEqual(group, alphabetical[offset:] + alphabetical[:offset])

        self.assertGreater(len(starts), 1)

    def test_short_sequence_is_repeated_to_fill_the_track(self):
        for name in ("Alpha", "Beta", "Gamma"):
            _business(name)

        strip = logo_strip()

        self.assertEqual(strip.business_count, 3)
        self.assertGreaterEqual(len(strip.items), MIN_TRACK_ITEMS)
        self.assertEqual(len(strip.items) % strip.business_count, 0)

    def test_duration_stays_within_bounds(self):
        _business("Alpha")

        strip = logo_strip()

        self.assertGreaterEqual(strip.duration_seconds, MIN_DURATION_SECONDS)
        self.assertLessEqual(strip.duration_seconds, MAX_DURATION_SECONDS)
        self.assertTrue(strip.duration_css.endswith("s"))
