from django.conf import settings
from django.db import models
from django.urls import reverse
from wagtail.admin.panels import FieldPanel
from wagtail.fields import RichTextField
from wagtail.models import Page


class DirectoryListing(models.Model):
    """
    Directory presence for a product. Every product gets one automatically;
    toggle featured / show_in_directory rather than creating listings by hand.
    """

    product = models.OneToOneField(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="directory_listing",
    )

    featured = models.BooleanField(
        default=False,
    )

    show_in_directory = models.BooleanField(
        default=True,
        help_text="Uncheck to hide this product from the public directory.",
    )

    views = models.PositiveIntegerField(
        default=0,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = [
            "-featured",
            "product__name",
        ]
        verbose_name_plural = "directory listings"

    def __str__(self):
        return self.product.name

    def get_absolute_url(self):
        return reverse(
            "products:detail",
            kwargs={
                "slug": self.product.slug,
            },
        )


class DirectoryPage(Page):
    """CMS page for the public product directory (listing + search)."""

    intro = RichTextField(
        blank=True,
        help_text="Optional intro shown above the directory search and listings.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("intro"),
    ]

    parent_page_types = ["home.HomePage"]
    subpage_types = []
    max_count = 1

    class Meta:
        verbose_name = "Directory page"

    def serve(self, request, *args, **kwargs):
        # Public UI is handled by DirectoryIndexView at /directory/.
        from django.shortcuts import redirect

        return redirect("directory:index", permanent=False)

    def get_sitemap_urls(self, request=None):
        # This page only redirects, so it is never worth indexing; the sitemap
        # lists /directory/ itself instead. Wagtail defines this hook for the
        # purpose, which keeps the exclusion next to the redirect that causes it.
        return []


class ProductRequestStatus(models.TextChoices):
    """Where a visitor's product request stands in the staff queue."""

    OPEN = "open", "Open"
    RESOLVED = "resolved", "Resolved"
    DISMISSED = "dismissed", "Dismissed"


class ProductRequestQuerySet(models.QuerySet):
    def open(self):
        return self.filter(status=ProductRequestStatus.OPEN)


class ProductRequest(models.Model):
    """
    A product a visitor wants to see on the directory but could not find.

    Requests are the demand signal behind which products the registry adds
    next. Anyone may file one — signed in or not — and staff work them through
    the admin queue; nothing here publishes a listing on its own.
    """

    product_name = models.CharField(
        max_length=250,
        db_index=True,
        help_text="The product the visitor is looking for.",
    )

    # Free text, not a Category link: someone who cannot find a product does
    # not know our taxonomy either. Staff pick the real category when they
    # create the product.
    category_text = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="category",
        help_text="What kind of product this is, in the visitor's own words.",
    )

    details = models.TextField(
        blank=True,
        help_text="Anything else the visitor told us: brand, size, where they saw it.",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="product_requests",
    )

    guest_name = models.CharField(max_length=120, blank=True)

    guest_email = models.EmailField(blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)

    status = models.CharField(
        max_length=20,
        choices=ProductRequestStatus.choices,
        default=ProductRequestStatus.OPEN,
        db_index=True,
    )

    staff_notes = models.TextField(
        blank=True,
        help_text="Internal note on what was done with this request.",
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    resolved_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductRequestQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "product request"
        verbose_name_plural = "product requests"
        indexes = [
            models.Index(fields=["status", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.product_name} ({self.get_status_display()})"

    @property
    def requester_display(self):
        if self.user_id:
            return self.user.get_full_name() or self.user.get_username()
        if self.guest_name.strip():
            return self.guest_name.strip()
        return "Anonymous"

    @property
    def is_open(self):
        return self.status == ProductRequestStatus.OPEN
