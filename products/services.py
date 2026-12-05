"""Product write helpers shared by every save path.

Slugs stay unique across the registry, and products saved through a workflow
that supports a single variant update that variant (or create one) here, so the
admin, the owner dashboard and imports all write the same way.
"""

from simudza.utils.numbers import plain_decimal
from simudza.utils.slugs import save_with_unique_slug, unique_slug

from .models import Product, ProductVariant


def unique_product_slug(name, *, exclude_pk=None):
    """Build a unique slug from name, appending -2, -3, ... on collision."""
    return unique_slug(Product, name, fallback="product", exclude_pk=exclude_pk)


def save_product_with_unique_slug(product, *, name=None, save=None):
    """Save a product, keeping its slug unique against the rest of the registry."""
    return save_with_unique_slug(
        product, name or product.name, fallback="product", save=save
    )


def _variant_name_from_size(size_value, size_unit):
    if size_value is None and not size_unit:
        return "Standard"
    value = plain_decimal(size_value)
    unit = size_unit or ""
    label = f"{value} {unit}".strip()
    return label or "Standard"


def upsert_default_variant(
    product,
    *,
    size_value=None,
    size_unit="",
):
    """
    Update the product's first variant, or create one if none exist.
    Used by owner product saves and other single-variant write paths.
    """
    variant = product.variants.order_by("sort_order", "pk").first()
    if variant is None:
        variant = ProductVariant(
            product=product,
            name=_variant_name_from_size(size_value, size_unit),
        )
    variant.size_value = size_value
    variant.size_unit = size_unit or ""
    if not variant.name:
        variant.name = _variant_name_from_size(size_value, size_unit)
    variant.save()
    return variant


def ensure_marketplace_participation(product):
    """
    Marketplace lists (prices, inventory) are per-variant. When a product opts
    into the marketplace, ensure it has at least one variant so offer/inventory
    rows exist (created by variant post_save signals).
    """
    if not product.pk or not product.marketplace_enabled:
        return None
    existing = product.variants.order_by("sort_order", "pk").first()
    if existing is not None:
        return existing
    return upsert_default_variant(product)
