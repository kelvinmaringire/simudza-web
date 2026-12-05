"""Shared fixture for the discovery tests: one crawlable company and product."""

from django.contrib.auth import get_user_model
from django.utils import timezone

from businesses.models import Business
from categories.models import Category
from directory.models import DirectoryListing
from marketplace.settings import MarketplaceSettings
from marketplace.tests.helpers import add_sellable_variant
from products.models import Product


def set_marketplace_flags(**flags):
    settings_obj = MarketplaceSettings.load()
    for field, value in flags.items():
        setattr(settings_obj, field, value)
    settings_obj.save()
    return settings_obj


def set_seo_flags(**flags):
    from seo.settings import SeoSettings

    settings_obj = SeoSettings.load()
    for field, value in flags.items():
        setattr(settings_obj, field, value)
    settings_obj.save()
    return settings_obj


def build_registry(*, sellable=True):
    """
    A company and a product that are both visible in search.

    ``verified_at`` has to be set explicitly or both are stale from birth and
    nothing in the registry will list them.
    """
    now = timezone.now()
    owner = get_user_model().objects.create_user("owner", "owner@example.com", "pass")
    category = Category.objects.create(name="Beverages", slug="beverages")
    business = Business.objects.create(
        name="Fresh Co",
        slug="fresh-co",
        owner=owner,
        town_or_city="Harare",
        verified_at=now,
    )
    product = Product.objects.create(
        business=business,
        category=category,
        name="Fresh Tea",
        slug="fresh-tea",
        verified_at=now,
    )
    DirectoryListing.objects.get_or_create(product=product)
    if sellable:
        add_sellable_variant(product, price="10.00")
    return business, product, category
