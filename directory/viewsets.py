from django.urls import path
from wagtail.admin.panels import FieldPanel, MultiFieldPanel, ObjectList
from wagtail.admin.ui.tables import Column, DateColumn
from wagtail.admin.viewsets.model import ModelViewSet

from simudza.utils.admin_bulk_edit import BulkEditField, BulkEditViewSetMixin
from simudza.utils.admin_import_export import ImportExportViewSetMixin

from .forms import DirectoryListingForm, ProductRequestReviewForm
from .models import DirectoryListing, ProductRequest
from .resources import DirectoryListingResource, ProductRequestResource


class DirectoryListingViewSet(BulkEditViewSetMixin, ImportExportViewSetMixin, ModelViewSet):
    model = DirectoryListing
    resource_class = DirectoryListingResource

    bulk_edit_fields = [
        BulkEditField("featured"),
        BulkEditField("show_in_directory"),
    ]

    name = "directory_listing"
    menu_label = "Directory"
    menu_icon = "list-ul"

    add_to_admin_menu = False
    copy_view_enabled = False

    list_display = [
        "product",
        "featured",
        "show_in_directory",
        "views",
    ]

    list_filter = [
        "featured",
        "show_in_directory",
        "product__status",
        "product__category",
        "product__business",
    ]

    search_fields = [
        "product__name",
        "product__slug",
        "product__brand_name",
        "product__short_description",
    ]

    # Listings are auto-created with each product — edit toggles only.
    edit_handler = ObjectList(
        [
            MultiFieldPanel(
                [
                    FieldPanel("product", read_only=True),
                    FieldPanel("featured"),
                    FieldPanel("show_in_directory"),
                    FieldPanel("views", read_only=True),
                ],
                heading="Directory visibility",
            ),
        ],
        base_form_class=DirectoryListingForm,
    )

    inspect_view_enabled = True

    inspect_view_fields = [
        "product",
        "featured",
        "show_in_directory",
        "views",
        "created_at",
        "updated_at",
    ]

    def get_common_view_kwargs(self, **kwargs):
        view_kwargs = super().get_common_view_kwargs(**kwargs)
        # No manual create/delete — listings come from products.
        view_kwargs["add_url_name"] = None
        view_kwargs["delete_url_name"] = None
        return view_kwargs

    def get_urlpatterns(self):
        conv = self.pk_path_converter
        patterns = [
            path("", self.index_view, name="index"),
            path("results/", self.index_results_view, name="index_results"),
            path(f"edit/<{conv}:pk>/", self.edit_view, name="edit"),
            path(f"history/<{conv}:pk>/", self.history_view, name="history"),
            path(
                f"history-results/<{conv}:pk>/",
                self.history_results_view,
                name="history_results",
            ),
            path(f"usage/<{conv}:pk>/", self.usage_view, name="usage"),
            path(f"inspect/<{conv}:pk>/", self.inspect_view, name="inspect"),
        ]
        patterns.extend(self.import_export_urlpatterns())
        return patterns


class ProductRequestViewSet(ImportExportViewSetMixin, ModelViewSet):
    """Staff queue for products visitors asked the directory to carry."""

    model = ProductRequest
    resource_class = ProductRequestResource

    name = "product_request"
    menu_label = "Product requests"
    menu_icon = "clipboard-list"

    add_to_admin_menu = False

    # Requests come from the public form; staff review them, never author them.
    add_view_enabled = False
    copy_view_enabled = False
    delete_view_enabled = False

    list_display = [
        "product_name",
        Column("category_text", label="Category", sort_key="category_text"),
        Column("requester_display", label="Requester", accessor="requester_display"),
        Column("status", label="Status", accessor="get_status_display"),
        DateColumn("created_at", label="Requested", sort_key="created_at"),
    ]

    list_filter = [
        "status",
    ]

    search_fields = [
        "product_name",
        "category_text",
        "details",
        "staff_notes",
        "guest_name",
        "guest_email",
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
    ]

    edit_handler = ObjectList(
        [
            MultiFieldPanel(
                [
                    FieldPanel("product_name", read_only=True),
                    FieldPanel("category_text", read_only=True),
                    FieldPanel("details", read_only=True),
                    FieldPanel("guest_name", read_only=True),
                    FieldPanel("guest_email", read_only=True),
                    FieldPanel("created_at", read_only=True),
                ],
                heading="Request",
            ),
            MultiFieldPanel(
                [
                    FieldPanel("status"),
                    FieldPanel("staff_notes"),
                ],
                heading="Review",
            ),
        ],
        base_form_class=ProductRequestReviewForm,
    )

    inspect_view_enabled = True

    inspect_view_fields = [
        "product_name",
        "category_text",
        "details",
        "user",
        "guest_name",
        "guest_email",
        "ip_address",
        "status",
        "staff_notes",
        "reviewed_by",
        "resolved_at",
        "created_at",
        "updated_at",
    ]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("user", "reviewed_by")
        )
