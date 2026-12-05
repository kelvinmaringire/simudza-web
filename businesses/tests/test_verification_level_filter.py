from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from businesses.models import Business
from businesses.verification.levels import VerificationLevel, parse_level
from categories.models import Category
from directory.models import DirectoryListing
from marketplace.tests.helpers import add_sellable_variant
from products.models import Product


class ParseLevelTests(TestCase):
    def test_known_value(self):
        self.assertEqual(
            parse_level("simudza_verified"), VerificationLevel.SIMUDZA_VERIFIED
        )

    def test_blank_and_unknown_are_none(self):
        self.assertIsNone(parse_level(""))
        self.assertIsNone(parse_level(None))
        self.assertIsNone(parse_level("nonsense"))


class VerificationLevelFilterTests(TestCase):
    """The drawer filters Companies and the Directory by verification level."""

    def setUp(self):
        owner = get_user_model().objects.create_user("o", "o@example.com", "pass")
        category = Category.objects.create(name="Cat", slug="cat")
        self.businesses = {}
        for level in VerificationLevel:
            business = Business.objects.create(
                name=f"{level.value} co",
                slug=f"{level.value}-co",
                owner=owner,
                verified_at=timezone.now(),
                verification_level=level,
            )
            product = Product.objects.create(
                business=business,
                category=category,
                name=f"{level.value} item",
                slug=f"{level.value}-item",
                verified_at=timezone.now(),
            )
            add_sellable_variant(product, price="10.00")
            DirectoryListing.objects.get_or_create(product=product)
            self.businesses[level] = business

    def _get(self, name, **params):
        return self.client.get(reverse(name), params, HTTP_HOST="localhost")

    def test_businesses_filter_by_level(self):
        response = self._get(
            "businesses:results",
            verification_level=VerificationLevel.SOURCE_VERIFIED,
        )
        names = {b.name for b in response.context["businesses"]}
        self.assertEqual(names, {"source_verified co"})

    def test_businesses_unknown_level_is_ignored(self):
        response = self._get("businesses:results", verification_level="bogus")
        self.assertEqual(
            len(response.context["businesses"]), len(VerificationLevel)
        )

    def test_businesses_drawer_lists_levels_not_town_or_verified_only(self):
        response = self._get("businesses:index")
        self.assertContains(response, 'name="verification_level"')
        self.assertContains(response, VerificationLevel.SIMUDZA_VERIFIED.label)
        self.assertContains(response, VerificationLevel.SOURCE_VERIFIED.label)
        self.assertNotContains(response, 'name="town_or_city"')
        self.assertNotContains(response, "Verified only")

    def test_directory_filter_by_level(self):
        response = self._get(
            "directory:results",
            verification_level=VerificationLevel.SIMUDZA_VERIFIED,
        )
        names = {l.product.name for l in response.context["listings"]}
        self.assertEqual(names, {"simudza_verified item"})

    def test_directory_drawer_lists_levels_not_town_or_verified_only(self):
        response = self._get("directory:index")
        self.assertContains(response, 'name="verification_level"')
        self.assertContains(response, VerificationLevel.SOURCE_VERIFIED.label)
        self.assertNotContains(response, 'name="town_or_city"')
        self.assertNotContains(response, "Verified only")


class VerificationVisibilitySwitchTests(TestCase):
    """One site-wide switch (Simudza settings) hides verification levels."""

    def setUp(self):
        owner = get_user_model().objects.create_user("o", "o@example.com", "pass")
        category = Category.objects.create(name="Cat", slug="cat")
        for level in (VerificationLevel.SIMUDZA_VERIFIED, VerificationLevel.UNVERIFIED):
            business = Business.objects.create(
                name=f"{level.value} co",
                slug=f"{level.value}-co",
                owner=owner,
                verified_at=timezone.now(),
                verification_level=level,
            )
            product = Product.objects.create(
                business=business,
                category=category,
                name=f"{level.value} item",
                slug=f"{level.value}-item",
                verified_at=timezone.now(),
                marketplace_enabled=True,
            )
            add_sellable_variant(product, price="10.00")
            DirectoryListing.objects.get_or_create(product=product)
        self.verified_business = Business.objects.get(slug="simudza_verified-co")
        self.verified_product = Product.objects.get(slug="simudza_verified-item")

    def _switch(self, on):
        from home.models import SimudzaSettings

        settings_obj = SimudzaSettings.load()
        settings_obj.show_verification_levels = on
        settings_obj.save()

    def _get(self, url, **params):
        return self.client.get(url, params, HTTP_HOST="localhost")

    def test_default_is_on(self):
        from home.models import verification_levels_visible

        self.assertTrue(verification_levels_visible())
        response = self._get(reverse("businesses:index"))
        self.assertContains(response, 'name="verification_level"')

    def test_off_hides_filters_on_companies_directory_and_marketplace(self):
        self._switch(False)
        for name in ("businesses:index", "directory:index"):
            response = self._get(reverse(name))
            self.assertNotContains(response, 'name="verification_level"')
        response = self._get(reverse("marketplace:index"))
        self.assertNotContains(response, 'name="verified"')

    def test_off_hides_badges_and_dots(self):
        label = VerificationLevel.SIMUDZA_VERIFIED.label
        response = self._get(
            reverse("businesses:detail", args=[self.verified_business.slug])
        )
        self.assertContains(response, label)
        self._switch(False)
        response = self._get(
            reverse("businesses:detail", args=[self.verified_business.slug])
        )
        self.assertNotContains(response, label)
        response = self._get(reverse("businesses:index"))
        self.assertNotContains(response, 'role="img"')

    def test_off_hides_product_page_trust_label(self):
        label = VerificationLevel.SIMUDZA_VERIFIED.label
        url = reverse("products:detail", args=[self.verified_product.slug])
        self.assertContains(self._get(url), label)
        self._switch(False)
        self.assertNotContains(self._get(url), label)

    def test_off_ignores_stale_level_filter_urls(self):
        self._switch(False)
        response = self._get(
            reverse("businesses:results"),
            verification_level=VerificationLevel.SIMUDZA_VERIFIED,
        )
        self.assertEqual(len(response.context["businesses"]), 2)
        response = self._get(
            reverse("directory:results"),
            verification_level=VerificationLevel.SIMUDZA_VERIFIED,
        )
        self.assertEqual(len(response.context["listings"]), 2)
        response = self._get(reverse("marketplace:results"), verified="true")
        self.assertEqual(len(response.context["products"]), 2)
