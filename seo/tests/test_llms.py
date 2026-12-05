from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.test.client import RequestFactory
from django.utils import timezone

from businesses.models import Business
from home.models import SimudzaSettings
from products.models import Product
from seo.llms import build_llms_full_txt

from .helpers import build_registry, set_marketplace_flags


class LlmsTxtTests(TestCase):
    def setUp(self):
        # The full file is cached; without this it leaks between tests.
        cache.clear()
        self.business, self.product, _ = build_registry()

    def _body(self, path):
        response = self.client.get(path, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        return response.content.decode()

    # --- the short guide ----------------------------------------------------

    def test_index_orients_a_reader_and_points_at_the_rest(self):
        body = self._body("/llms.txt")
        self.assertTrue(body.startswith("# "))
        self.assertIn("## Browse", body)
        self.assertIn("http://localhost/llms-full.txt", body)
        self.assertIn("http://localhost/sitemap.xml", body)

    def test_verification_levels_come_from_the_domain(self):
        from businesses.verification.levels import level_legend

        body = self._body("/llms.txt")
        for meta in level_legend():
            with self.subTest(level=meta.label):
                self.assertIn(meta.label, body)

    def test_the_index_does_not_dump_listings(self):
        self.assertNotIn(self.business.get_absolute_url(), self._body("/llms.txt"))

    # --- the full listing ---------------------------------------------------

    def test_full_lists_the_visible_company_and_product(self):
        body = self._body("/llms-full.txt")
        self.assertIn(f"http://localhost{self.business.get_absolute_url()}", body)
        self.assertIn(f"http://localhost{self.product.get_absolute_url()}", body)
        self.assertIn("Harare", body)

    def test_full_leaves_out_a_stale_listing(self):
        Business.objects.filter(pk=self.business.pk).update(
            verified_at=timezone.now() - timedelta(days=400),
        )
        cache.clear()
        body = self._body("/llms-full.txt")
        self.assertNotIn(f"http://localhost{self.business.get_absolute_url()}", body)

    def test_full_publishes_no_contact_details(self):
        Business.objects.filter(pk=self.business.pk).update(
            phone="+263 77 000 0000",
            email="hello@fresh.example",
            address="12 Example Road, Harare",
        )
        cache.clear()
        body = self._body("/llms-full.txt")
        for secret in ("+263 77 000 0000", "hello@fresh.example", "12 Example Road"):
            with self.subTest(secret=secret):
                self.assertNotIn(secret, body)

    def test_cap_truncates_and_says_so(self):
        second = Product.objects.create(
            business=self.business,
            category=self.product.category,
            name="Second Tea",
            slug="second-tea",
            verified_at=timezone.now(),
        )
        request = RequestFactory().get("/llms-full.txt", HTTP_HOST="localhost")
        # Caps passed explicitly rather than creating thousands of rows.
        body = build_llms_full_txt(request, max_businesses=1, max_products=1)
        self.assertIn("Listing 1 of 2 products", body)
        self.assertIn("sitemap.xml", body)
        self.assertNotIn(second.get_absolute_url(), body)

    # --- the site-wide switches ---------------------------------------------

    def test_marketplace_section_follows_the_marketplace_switch(self):
        set_marketplace_flags(marketplace_enabled=True)
        cache.clear()
        self.assertIn("## Available to buy now", self._body("/llms-full.txt"))

        set_marketplace_flags(marketplace_enabled=False)
        cache.clear()
        body = self._body("/llms-full.txt")
        self.assertNotIn("## Available to buy now", body)
        self.assertNotIn("/marketplace/", body)

    def test_hiding_verification_levels_hides_them_here_too(self):
        settings_obj = SimudzaSettings.load()
        settings_obj.show_verification_levels = False
        settings_obj.save()
        cache.clear()
        body = self._body("/llms-full.txt")
        self.assertNotIn("## What verification levels mean", body)
        self.assertNotIn(self.business.level_meta.label, body)

    # --- caching ------------------------------------------------------------

    def test_the_full_file_is_built_once_and_cached(self):
        with patch("seo.llms.build_llms_full_txt", return_value="cached\n") as build:
            self._body("/llms-full.txt")
            self._body("/llms-full.txt")
        self.assertEqual(build.call_count, 1)
