import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models, transaction
from django.db.models import DecimalField, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel

from wagtail.admin.panels import FieldPanel
from wagtail.fields import RichTextField
from wagtail.models import Orderable, Page

from inventory.models import in_stock_q
from marketplace.cart.cart_lifecycle import CartStatus, lifecycle_status_for_cart
from marketplace.settings import TaxPricingMode


class FulfilmentMethod(models.TextChoices):
    COLLECTION = "collection", "Collection"
    DELIVERY = "delivery", "Delivery"


class PaymentProvider(models.TextChoices):
    PAYSTACK = "paystack", "Paystack"


class PaymentStatus(models.TextChoices):
    UNPAID = "unpaid", "Unpaid"
    PENDING = "pending", "Pending"
    PAID = "paid", "Paid"
    FAILED = "failed", "Failed"
    ABANDONED = "abandoned", "Abandoned"


def offer_on_sale_q(prefix=""):
    """Priced and switched on for sale."""
    return Q(**{f"{prefix}is_available": True, f"{prefix}price__isnull": False})


def sellable_variant_q(prefix=""):
    """
    Can be bought now: product opted into marketplace, offer on sale, and
    either unlimited stock mode or tracked with available units.
    ``prefix`` is the path to a ProductVariant.
    """
    offer = f"{prefix}offer__"
    on_sale = offer_on_sale_q(offer)
    in_marketplace = Q(**{f"{prefix}product__marketplace_enabled": True})
    tracked = Q(**{f"{offer}stock_mode": "tracked"}) & in_stock_q(
        f"{prefix}inventory__"
    )
    unlimited = Q(**{f"{offer}stock_mode": "unlimited"})
    return in_marketplace & on_sale & (tracked | unlimited)


class VariantOffer(models.Model):
    """
    Selling terms for a product variant. One row per variant, auto-created on save.
    """

    class StockMode(models.TextChoices):
        TRACKED = "tracked", "Track stock"
        UNLIMITED = "unlimited", "No stock limit"

    variant = models.OneToOneField(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="offer",
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    is_available = models.BooleanField(
        default=True,
        help_text="Untick to stop selling this variant without deleting its price.",
    )
    stock_mode = models.CharField(
        max_length=20,
        choices=StockMode.choices,
        default=StockMode.UNLIMITED,
        help_text=(
            "Track stock: enforce available quantity and reservations. "
            "No stock limit: Simudza does not cap quantity; still needs a price "
            "and an active offer. Does not guarantee the seller can fulfil every order."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["variant__product__name", "variant__sort_order"]
        verbose_name = "offer"
        verbose_name_plural = "offers"
        constraints = [
            models.CheckConstraint(
                condition=Q(price__isnull=True) | Q(price__gte=0),
                name="variantoffer_price_not_negative",
            ),
        ]

    def __str__(self):
        price = f"${self.price}" if self.price is not None else "no price"
        return f"{self.variant.product.name} — {self.variant.label} ({price})"


class CartQuerySet(models.QuerySet):
    def open(self):
        return self.filter(
            converted_at__isnull=True,
            merged_into__isnull=True,
        )

    def with_value(self):
        return self.annotate(
            cart_value=Coalesce(
                Sum(
                    F("items__quantity") * F("items__price_snapshot"),
                    filter=Q(items__removed_at__isnull=True),
                ),
                Decimal("0"),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )

    def with_lifecycle(self, *, now=None):
        from marketplace.cart.cart_lifecycle import annotate_lifecycle

        return annotate_lifecycle(self, now=now)


class Cart(ClusterableModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="carts",
        null=True,
        blank=True,
    )
    token = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    last_activity_at = models.DateTimeField(default=timezone.now)
    converted_at = models.DateTimeField(null=True, blank=True)
    merged_into = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="merged_from",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CartQuerySet.as_manager()

    class Meta:
        ordering = ["-last_activity_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(
                    converted_at__isnull=True,
                    merged_into__isnull=True,
                    user__isnull=False,
                ),
                name="unique_open_cart_per_user",
            ),
        ]

    def __str__(self):
        if self.user_id:
            return f"Cart for {self.user}"
        return f"Guest cart {self.token}"

    @property
    def item_count(self):
        return sum(
            item.quantity
            for item in self.items.filter(removed_at__isnull=True)
        )

    @property
    def lifecycle_status(self) -> CartStatus:
        annotated = self.__dict__.get("lifecycle_status_code")
        if isinstance(annotated, str):
            return CartStatus(annotated)
        return lifecycle_status_for_cart(
            last_activity_at=self.last_activity_at,
            converted_at=self.converted_at,
            merged_into_id=self.merged_into_id,
        )


class CartItem(Orderable):
    cart = ParentalKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(default=1)
    price_snapshot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    added_at = models.DateTimeField(default=timezone.now)
    removed_at = models.DateTimeField(null=True, blank=True)

    panels = [
        FieldPanel("variant"),
        FieldPanel("quantity"),
        FieldPanel("price_snapshot"),
        FieldPanel("added_at"),
        FieldPanel("removed_at"),
    ]

    class Meta(Orderable.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "variant"],
                name="unique_cart_variant",
            ),
        ]

    def __str__(self):
        return f"{self.variant} × {self.quantity}"

    @property
    def is_live(self):
        return self.removed_at is None


class CartEvent(models.Model):
    class Kind(models.TextChoices):
        ADDED = "added", "Added"
        QUANTITY_CHANGED = "quantity_changed", "Quantity changed"
        REMOVED = "removed", "Removed"
        MERGED = "merged", "Merged"
        CONVERTED = "converted", "Converted"

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="events",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cart_events",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    quantity = models.PositiveIntegerField(default=0)
    quantity_delta = models.IntegerField(default=0)
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["kind", "created_at"]),
        ]

    def __str__(self):
        return f"{self.cart_id} {self.kind}"


class Order(ClusterableModel):
    class OrderStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        FULFILLED = "fulfilled", "Fulfilled"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    status = models.CharField(
        max_length=20,
        choices=OrderStatus,
        default=OrderStatus.PENDING,
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_enabled = models.BooleanField(default=False)
    tax_pricing_mode = models.CharField(
        max_length=20,
        choices=TaxPricingMode.choices,
        blank=True,
    )
    tax_rate = models.DecimalField(max_digits=6, decimal_places=4, default=0)
    tax_base = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    customer_name = models.CharField(max_length=200, blank=True)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=32, blank=True)
    fulfilment_method = models.CharField(
        max_length=20,
        choices=FulfilmentMethod.choices,
        blank=True,
    )
    delivery_city = models.CharField(max_length=120, blank=True)
    delivery_suburb = models.CharField(max_length=120, blank=True)
    delivery_street = models.CharField(max_length=250, blank=True)
    delivery_instructions = models.TextField(blank=True)
    payment_provider = models.CharField(
        max_length=32,
        choices=PaymentProvider.choices,
        blank=True,
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    payment_reference = models.CharField(max_length=100, blank=True, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment_reference"],
                condition=~Q(payment_reference=""),
                name="unique_order_payment_reference_nonempty",
            ),
        ]

    def __str__(self):
        return f"Order #{self.pk}"


class OrderItem(Orderable):
    order = ParentalKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    product_name = models.CharField(max_length=250)
    variant_label = models.CharField(max_length=200, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    panels = [
        FieldPanel("product"),
        FieldPanel("variant"),
        FieldPanel("product_name"),
        FieldPanel("variant_label"),
        FieldPanel("unit_price"),
        FieldPanel("quantity"),
    ]

    class Meta(Orderable.Meta):
        pass

    def __str__(self):
        return f"{self.product_name} × {self.quantity}"

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class Checkout(models.Model):
    class CheckoutStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="checkouts",
    )
    cart = models.ForeignKey(
        Cart,
        on_delete=models.PROTECT,
        related_name="checkouts",
    )
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=CheckoutStatus,
        default=CheckoutStatus.PENDING,
    )
    order = models.OneToOneField(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="checkout",
    )
    customer_name = models.CharField(max_length=200, blank=True)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=32, blank=True)
    fulfilment_method = models.CharField(
        max_length=20,
        choices=FulfilmentMethod.choices,
        blank=True,
    )
    delivery_city = models.CharField(max_length=120, blank=True)
    delivery_suburb = models.CharField(max_length=120, blank=True)
    delivery_street = models.CharField(max_length=250, blank=True)
    delivery_instructions = models.TextField(blank=True)
    payment_provider = models.CharField(
        max_length=32,
        choices=PaymentProvider.choices,
        blank=True,
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    payment_reference = models.CharField(max_length=100, blank=True, db_index=True)
    payment_access_code = models.CharField(max_length=64, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    # Frozen tax / payable snapshot at Paystack initialize time.
    tax_enabled = models.BooleanField(default=False)
    tax_pricing_mode = models.CharField(
        max_length=20,
        choices=TaxPricingMode.choices,
        blank=True,
    )
    tax_rate = models.DecimalField(max_digits=6, decimal_places=4, default=0)
    tax_base = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    merchandise_subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=0
    )
    currency = models.CharField(max_length=3, blank=True)
    total_payable = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment_reference"],
                condition=~Q(payment_reference=""),
                name="unique_checkout_payment_reference_nonempty",
            ),
        ]

    def __str__(self):
        return f"Checkout #{self.pk} ({self.get_status_display()})"

    @transaction.atomic
    def complete(self):
        from marketplace.checkout.checkout_workflow import finish_paid_checkout

        return finish_paid_checkout(self)


class CheckoutStockReservation(models.Model):
    """Tracks inventory reserved while payment is pending."""

    checkout = models.ForeignKey(
        Checkout,
        on_delete=models.CASCADE,
        related_name="stock_reservations",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="checkout_reservations",
    )
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["checkout", "variant"],
                name="unique_checkout_variant_reservation",
            ),
        ]

    def __str__(self):
        return f"Checkout {self.checkout_id} — {self.variant_id} × {self.quantity}"


class MarketplacePage(Page):
    """CMS page for the public marketplace shop."""

    intro = RichTextField(
        blank=True,
        help_text="Optional intro shown above the marketplace search and products.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("intro"),
    ]

    parent_page_types = ["home.HomePage"]
    subpage_types = []
    max_count = 1

    class Meta:
        verbose_name = "Marketplace page"

    def serve(self, request, *args, **kwargs):
        from django.shortcuts import redirect

        from marketplace.availability import require_marketplace_enabled

        require_marketplace_enabled()
        return redirect("marketplace:index", permanent=False)

    def get_sitemap_urls(self, request=None):
        # Redirect-only, like DirectoryPage: the sitemap lists /marketplace/.
        return []
