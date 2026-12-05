import json

from django.db.models import Prefetch
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.utils.cache import patch_vary_headers
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView

from home.models import product_types_visible, verification_levels_visible
from products.models import Product, ProductImage, ProductVariantImage
from products.views import build_gallery
from seo.meta import listing_meta, marketplace_product_meta

from .availability import MarketplaceEnabledMixin, require_cart_enabled
from .models import MarketplacePage, VariantOffer
from .offers import sellable_variants
from .settings import get_marketplace_currency
from .services import (
    SORT_OPTIONS,
    SORT_ORDERING,
    apply_marketplace_filters,
    filter_marketplace_products,
    get_marketplace_categories,
    get_marketplace_makers,
    get_marketplace_origins,
    get_marketplace_products,
    get_related_marketplace_products,
    parse_price,
    sort_marketplace_products,
)
from marketplace.cart.cart_workflow import serialize_cart_lines, sync_cart

JSON_LD_ESCAPES = {ord("<"): "\\u003C", ord(">"): "\\u003E", ord("&"): "\\u0026"}


class MarketplaceProductQuerysetMixin(MarketplaceEnabledMixin):
    paginate_by = 24

    def get_search_query(self):
        return self.request.GET.get("q", "").strip()

    def get_filters(self):
        params = self.request.GET
        return {
            "category": params.get("category", "").strip(),
            "maker": params.get("maker", "").strip(),
            "origin": (
                params.get("origin", "").strip()
                if product_types_visible(self.request)
                else ""
            ),
            "min_price": parse_price(params.get("min_price", "")),
            "max_price": parse_price(params.get("max_price", "")),
            "verified": params.get("verified") == "true"
            and verification_levels_visible(self.request),
        }

    def get_sort_key(self):
        sort = self.request.GET.get("sort", "").strip()
        return sort if sort in SORT_ORDERING else "featured"

    def get_queryset(self):
        qs = filter_marketplace_products(
            get_marketplace_products().visible_in_search(),
            self.get_search_query(),
        )
        qs = apply_marketplace_filters(qs, self.get_filters())
        return sort_marketplace_products(qs, self.get_sort_key())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.copy()
        query.pop("page", None)
        filters = self.get_filters()
        catalogue = get_marketplace_products().visible_in_search()
        context.update(
            {
                "q": self.get_search_query(),
                "filters": filters,
                "filters_active": bool(self.get_search_query())
                or any(value not in (None, "", False) for value in filters.values()),
                "categories": get_marketplace_categories(catalogue),
                "makers": get_marketplace_makers(catalogue),
                "origins": get_marketplace_origins(catalogue),
                "sort": self.get_sort_key(),
                "sort_options": SORT_OPTIONS,
                "filter_querystring": query.urlencode(),
                "marketplace_page": MarketplacePage.objects.live().public().first(),
            }
        )
        return context


class MarketplaceIndexView(MarketplaceProductQuerysetMixin, ListView):
    model = Product
    context_object_name = "products"
    template_name = "marketplace/marketplace_page.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_meta"] = listing_meta(
            self.request,
            title="Marketplace",
            description=(
                "Zimbabwean products you can buy right now from the makers "
                "listed on Simudza."
            ),
        )
        return context

    def is_results_request(self):
        headers = self.request.headers
        return bool(headers.get("HX-Request")) and not headers.get(
            "HX-History-Restore-Request"
        )

    def get_template_names(self):
        if self.is_results_request():
            return ["marketplace/partials/product_results.html"]
        return super().get_template_names()

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        patch_vary_headers(response, ("HX-Request",))
        return response


class MarketplaceResultsView(MarketplaceProductQuerysetMixin, ListView):
    model = Product
    context_object_name = "products"
    template_name = "marketplace/partials/product_results.html"


class MarketplaceProductDetailView(MarketplaceEnabledMixin, DetailView):
    """Shoppable product page. Directory product pages live in the products app."""

    model = Product
    context_object_name = "product"
    template_name = "marketplace/product_detail.html"
    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        gallery = Prefetch(
            "images",
            queryset=ProductImage.objects.select_related("image").order_by(
                "sort_order",
                "pk",
            ),
        )
        return (
            Product.objects.served()
            .select_related(
                "business",
                "business__logo",
                "category",
                "category__parent",
                "image",
            )
            .prefetch_related(gallery)
        )

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        sellable = self.get_sellable_variants(self.object)
        if not sellable:
            return redirect(self.object.get_absolute_url())
        context = self.get_context_data(
            object=self.object,
            sellable_variants=sellable,
        )
        return self.render_to_response(context)

    def get_sellable_variants(self, product):
        images = Prefetch(
            "images",
            queryset=ProductVariantImage.objects.select_related("image").order_by(
                "sort_order",
                "pk",
            ),
        )
        return list(
            sellable_variants()
            .filter(product=product)
            .prefetch_related(images)
            .order_by("sort_order", "pk")
        )

    def get_selected_variant(self, variants):
        wanted = self.request.GET.get("variant", "")
        for variant in variants:
            if str(variant.pk) == wanted:
                return variant
        return variants[0] if variants else None

    def get_json_ld(self, product, gallery, sellable_variants):
        offers = []
        for variant in sellable_variants:
            available = variant.inventory.available_quantity
            in_stock = (
                variant.offer.stock_mode == VariantOffer.StockMode.UNLIMITED
                or available > 0
            )
            offer = {
                "@type": "Offer",
                "priceCurrency": get_marketplace_currency(),
                "price": str(variant.offer.price),
                "availability": (
                    "https://schema.org/InStock"
                    if in_stock
                    else "https://schema.org/OutOfStock"
                ),
            }
            if variant.inventory.sku:
                offer["sku"] = variant.inventory.sku
            if variant.inventory.barcode:
                offer["gtin"] = variant.inventory.barcode
            offers.append(offer)

        data = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": product.name,
            "url": self.request.build_absolute_uri(product.get_marketplace_url()),
            "offers": offers,
        }
        if product.short_description or product.description:
            data["description"] = product.short_description or product.description_text
        if product.brand_name or product.business_id:
            data["brand"] = {
                "@type": "Brand",
                "name": product.brand_name or product.business.name,
            }
        if gallery:
            data["image"] = [
                self.request.build_absolute_uri(
                    item["image"].get_rendition("max-960x960").url
                )
                for item in gallery
            ]
        return mark_safe(json.dumps(data).translate(JSON_LD_ESCAPES))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        product = self.object
        sellable = kwargs.get("sellable_variants")
        if sellable is None:
            sellable = self.get_sellable_variants(product)
        selected = self.get_selected_variant(sellable)
        available_quantity = (
            selected.inventory.available_quantity if selected else 0
        )
        gallery = build_gallery(product, sellable)

        image_index_by_variant = {}
        for index, item in enumerate(gallery):
            vid = item.get("variant_id")
            if vid is not None and vid not in image_index_by_variant:
                image_index_by_variant[vid] = index

        initial_image_index = 0
        if selected and selected.pk in image_index_by_variant:
            initial_image_index = image_index_by_variant[selected.pk]

        image_url = ""
        if selected and selected.pk in image_index_by_variant:
            swatch = gallery[image_index_by_variant[selected.pk]]["image"]
            image_url = swatch.get_rendition("fill-96x96").url
        elif product.image:
            image_url = product.image.get_rendition("fill-96x96").url

        cart_variants = []
        picker_options = []
        for variant in sellable:
            unlimited = (
                variant.offer.stock_mode == VariantOffer.StockMode.UNLIMITED
            )
            available = variant.inventory.available_quantity
            image_index = image_index_by_variant.get(variant.pk)
            own_images = list(variant.images.all())
            if own_images:
                variant_image_url = own_images[0].image.get_rendition(
                    "fill-96x96"
                ).url
            elif product.image:
                variant_image_url = product.image.get_rendition("fill-96x96").url
            else:
                variant_image_url = ""
            cart_variants.append(
                {
                    "id": variant.pk,
                    "label": variant.label,
                    "price": str(variant.offer.price),
                    "sizeDisplay": variant.size_display,
                    "sku": variant.inventory.sku,
                    "barcode": variant.inventory.barcode,
                    "stockMode": variant.offer.stock_mode,
                    "maxQty": 99 if unlimited else available,
                    "imageIndex": image_index,
                    "imageUrl": variant_image_url,
                }
            )
            picker_options.append(
                {
                    "variant": variant,
                    "image_index": image_index,
                    "swatch": own_images[0].image if own_images else None,
                }
            )

        context.update(
            {
                "business": product.business,
                "gallery": gallery,
                "sellable_variants": sellable,
                "selected_variant": selected,
                "initial_image_index": initial_image_index,
                "variant_options": cart_variants,
                "picker_options": picker_options,
                "cart_image_url": image_url,
                "cart_product_name": product.name,
                "cart_product_url": product.get_marketplace_url(),
                "available_quantity": available_quantity,
                "in_stock": any(
                    v.offer.stock_mode == VariantOffer.StockMode.UNLIMITED
                    or v.inventory.available_quantity > 0
                    for v in sellable
                ),
                "low_stock": bool(
                    selected
                    and selected.offer.stock_mode
                    == VariantOffer.StockMode.TRACKED
                    and available_quantity > 0
                    and selected.inventory.is_low_stock
                ),
                "related_products": get_related_marketplace_products(product),
                "product_json_ld": self.get_json_ld(
                    product,
                    gallery,
                    sellable,
                ),
                "page_meta": marketplace_product_meta(product, self.request),
            }
        )
        return context


def _parse_sync_body(request):
    if request.content_type and "application/json" in request.content_type:
        try:
            data = json.loads(request.body.decode() or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    raw = request.POST.get("payload", "")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


@require_POST
def cart_sync(request):
    """Sync localStorage cart snapshot to cart sessions and analytics."""
    require_cart_enabled()
    body = _parse_sync_body(request)
    token = body.get("token")
    items = body.get("items")
    if not token:
        return HttpResponse(status=400)
    if not isinstance(items, list):
        return HttpResponse(status=400)

    user = request.user if request.user.is_authenticated else None
    apply = body.get("apply", True)
    if not isinstance(apply, bool):
        apply = str(apply).lower() in ("1", "true", "yes")
    cart = sync_cart(token=token, user=user, items=items, apply=apply)

    if user:
        lines = serialize_cart_lines(cart) if cart else []
        payload = {"items": lines}
        if cart is not None:
            payload["token"] = str(cart.token)
        return JsonResponse(payload)

    if cart is not None and str(cart.token) != str(token):
        return JsonResponse({"token": str(cart.token)}, status=200)
    return HttpResponse(status=204)
