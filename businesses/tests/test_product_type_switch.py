from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from businesses.models import Business
from categories.models import Category
from directory.models import DirectoryListing
from home.models import SimudzaSettings, product_types_visible
from marketplace.tests.helpers import add_sellable_variant
from products.models import Product


class ProductTypeSwitchTests(TestCase):
    """One site-wide switch (Simudza settings) hides product types."""

    def setUp(self):
        owner = get_user_model().objects.create_user("o", "o@example.com", "pass")
        category = Category.objects.create(name="Cat", slug="cat")
        self.business = Business.objects.create(
            name="Grower Co",
            slug="grower-co",
            owner=owner,
            verified_at=timezone.now(),
        )
        self.grown = Product.objects.create(
            business=self.business,
            category=category,
            name="Maize",
            slug="maize",
            verified_at=timezone.now(),
            marketplace_enabled=True,
            origin_type=Product.OriginType.GROWN_IN_ZIMBABWE,
        )
        self.made = Product.objects.create(
            business=self.business,
            category=category,
            name="Biscuit",
            slug="biscuit",
            verified_at=timezone.now(),
            marketplace_enabled=True,
            origin_type=Product.OriginType.MADE_IN_ZIMBABWE,
        )
        for product in (self.grown, self.made):
            add_sellable_variant(product, price="10.00")
            DirectoryListing.objects.get_or_create(product=product)
        self.grown_label = Product.OriginType.GROWN_IN_ZIMBABWE.label

    def _switch(self, on):
        settings_obj = SimudzaSettings.load()
        settings_obj.show_product_types = on
        settings_obj.save()

    def _get(self, url, **params):
        return self.client.get(url, params, HTTP_HOST="localhost")

    def test_default_is_on(self):
        self.assertTrue(product_types_visible())
        self.assertContains(self._get(reverse("directory:index")), 'name="origin_type"')
        self.assertContains(self._get(reverse("marketplace:index")), 'name="origin"')
        self.assertContains(
            self._get(reverse("products:detail", args=[self.grown.slug])),
            self.grown_label,
        )

    def test_off_removes_type_filters(self):
        self._switch(False)
        self.assertNotContains(self._get(reverse("directory:index")), 'name="origin_type"')
        self.assertNotContains(self._get(reverse("marketplace:index")), 'name="origin"')

    def test_off_hides_type_on_product_and_company_pages(self):
        self._switch(False)
        for url in (
            reverse("products:detail", args=[self.grown.slug]),
            reverse("marketplace:product_detail", args=[self.grown.slug]),
            reverse("businesses:detail", args=[self.business.slug]),
        ):
            response = self._get(url)
            self.assertNotContains(response, self.grown_label)
            self.assertNotContains(response, "/product-classification/")

    def test_off_ignores_stale_type_filter_urls(self):
        self._switch(False)
        response = self._get(
            reverse("directory:results"),
            origin_type=Product.OriginType.GROWN_IN_ZIMBABWE,
        )
        self.assertEqual(len(response.context["listings"]), 2)
        response = self._get(
            reverse("marketplace:results"),
            origin=Product.OriginType.GROWN_IN_ZIMBABWE,
        )
        self.assertEqual(len(response.context["products"]), 2)

    def test_on_still_filters_by_type(self):
        response = self._get(
            reverse("directory:results"),
            origin_type=Product.OriginType.GROWN_IN_ZIMBABWE,
        )
        self.assertEqual(len(response.context["listings"]), 1)
