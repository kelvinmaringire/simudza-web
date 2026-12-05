from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from reviews.models import ProductReview

from .models import Product, ProductImage, ProductVariant, ProductVariantImage
from .quality import refresh_product_quality


def _refresh_product_pk(pk):
    refresh_product_quality(Product.objects.filter(pk=pk))


def _schedule_product_refresh(pk):
    transaction.on_commit(lambda: _refresh_product_pk(pk), robust=True)


@receiver(post_save, sender=Product)
def product_quality_on_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    _schedule_product_refresh(instance.pk)


@receiver(post_save, sender=Product)
def product_marketplace_participation_on_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    from .services import ensure_marketplace_participation

    ensure_marketplace_participation(instance)


@receiver(post_save, sender=ProductImage)
def product_child_quality_on_save(sender, instance, raw=False, **kwargs):
    if raw or not instance.product_id:
        return
    _schedule_product_refresh(instance.product_id)


@receiver(post_delete, sender=ProductImage)
def product_child_quality_on_delete(sender, instance, **kwargs):
    if instance.product_id:
        _schedule_product_refresh(instance.product_id)


def _variant_product_pk(variant_id):
    if not variant_id:
        return None
    return (
        ProductVariant.objects.filter(pk=variant_id)
        .values_list("product_id", flat=True)
        .first()
    )


@receiver(post_save, sender=ProductVariant)
def product_variant_quality_on_save(sender, instance, raw=False, **kwargs):
    if raw or not instance.product_id:
        return
    _schedule_product_refresh(instance.product_id)


@receiver(post_delete, sender=ProductVariant)
def product_variant_quality_on_delete(sender, instance, **kwargs):
    if instance.product_id:
        _schedule_product_refresh(instance.product_id)


@receiver(post_save, sender=ProductVariantImage)
def product_variant_image_quality_on_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    product_pk = _variant_product_pk(instance.variant_id)
    if product_pk:
        _schedule_product_refresh(product_pk)


@receiver(post_delete, sender=ProductVariantImage)
def product_variant_image_quality_on_delete(sender, instance, **kwargs):
    product_pk = _variant_product_pk(instance.variant_id)
    if product_pk:
        _schedule_product_refresh(product_pk)


@receiver(post_save, sender=ProductReview)
def product_review_quality_on_save(sender, instance, raw=False, **kwargs):
    if raw or not instance.product_id:
        return
    _schedule_product_refresh(instance.product_id)
