from datetime import timedelta
from xml.etree import ElementTree

from django.test import TestCase
from django.utils import timezone

from businesses.models import Business
from businesses.verification.levels import LifecycleStatus
from directory.models import DirectoryListing
from seo.sitemaps import SITEMAPS

from .helpers import build_registry, set_marketplace_flags

LOC = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"


class SitemapTests(TestCase):
    def setUp(self):
        self.business, self.product, _ = build_registry()

    def _body(self, path):
        response = self.client.get(path, HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def _locations(self, path):
        root = ElementTree.fromstring(self._body(path))
        return [element.text for element in root.iter(LOC)]

    # --- the index ----------------------------------------------------------

    def test_index_parses_and_lists_every_section(self):
        locations = self._locations("/sitemap.xml")
        for section in SITEMAPS:
            with self.subTest(section=section):
                self.assertIn(
                    f"http://localhost/sitemap-{section}.xml",
                    locations,
                )

    def test_sections_use_the_request_origin(self):
        # Not the Wagtail Site row, which this project left as "localhost:80".
        for location in self._locations("/sitemap-businesses.xml"):
            self.assertTrue(location.startswith("http://localhost/"), location)

    # --- visibility is the registry's rule, not a second opinion -------------

    def test_visible_business_and_product_are_listed(self):
        self.assertIn(
            f"http://localhost{self.business.get_absolute_url()}",
            self._locations("/sitemap-businesses.xml"),
        )
        self.assertIn(
            f"http://localhost{self.product.get_absolute_url()}",
            self._locations("/sitemap-products.xml"),
        )

    def test_stale_business_is_not_listed(self):
        Business.objects.filter(pk=self.business.pk).update(
            verified_at=timezone.now() - timedelta(days=400),
        )
        self.assertNotIn(
            f"http://localhost{self.business.get_absolute_url()}",
            self._locations("/sitemap-businesses.xml"),
        )

    def test_discontinued_business_is_not_listed(self):
        Business.objects.filter(pk=self.business.pk).update(
            lifecycle_status=LifecycleStatus.DISCONTINUED,
        )
        self.assertNotIn(
            f"http://localhost{self.business.get_absolute_url()}",
            self._locations("/sitemap-businesses.xml"),
        )

    def test_offline_business_takes_its_products_with_it(self):
        Business.objects.filter(pk=self.business.pk).update(is_active=False)
        self.assertEqual(self._locations("/sitemap-businesses.xml"), [])
        self.assertEqual(self._locations("/sitemap-products.xml"), [])

    def test_blank_slug_is_not_listed(self):
        Business.objects.filter(pk=self.business.pk).update(slug="")
        body = self._body("/sitemap-businesses.xml")
        self.assertNotIn("/businesses//", body)

    def test_product_hidden_from_the_directory_is_not_listed(self):
        DirectoryListing.objects.filter(product=self.product).update(
            show_in_directory=False,
        )
        self.assertNotIn(
            f"http://localhost{self.product.get_absolute_url()}",
            self._locations("/sitemap-products.xml"),
        )

    # --- CMS pages ----------------------------------------------------------

    def test_homepage_is_listed_and_redirect_pages_are_not(self):
        locations = self._locations("/sitemap-pages.xml")
        self.assertIn("http://localhost/", locations)
        # DirectoryPage and MarketplacePage only redirect, so they opt out via
        # get_sitemap_urls(). Their listing views are in the static section.
        for path in ("/directory-page/", "/marketplace-page/"):
            self.assertNotIn(f"http://localhost{path}", locations)

    def test_categories_are_never_listed(self):
        # Category.get_absolute_url() reverses a route that does not exist.
        for section in SITEMAPS:
            self.assertNotIn("/categories/", self._body(f"/sitemap-{section}.xml"))

    # --- the marketplace switch ---------------------------------------------

    def test_marketplace_urls_appear_while_the_marketplace_is_on(self):
        set_marketplace_flags(marketplace_enabled=True)
        self.assertIn(
            f"http://localhost{self.product.get_marketplace_url()}",
            self._locations("/sitemap-marketplace.xml"),
        )
        self.assertIn(
            "http://localhost/marketplace/",
            self._locations("/sitemap-static.xml"),
        )

    def test_marketplace_urls_vanish_when_it_is_switched_off(self):
        set_marketplace_flags(marketplace_enabled=False)
        self.assertEqual(self._locations("/sitemap-marketplace.xml"), [])
        self.assertNotIn(
            "http://localhost/marketplace/",
            self._locations("/sitemap-static.xml"),
        )

    def test_unknown_section_is_404(self):
        response = self.client.get("/sitemap-nonsense.xml", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 404)
