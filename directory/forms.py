from wagtail.admin.forms import WagtailAdminModelForm
from wagtail.admin.forms.models import formfield_for_dbfield

from .models import DirectoryListing, ProductRequest
from .services import review_product_request


class DirectoryListingForm(WagtailAdminModelForm):
    class Meta:
        model = DirectoryListing
        # Required so Wagtail widget overrides are applied.
        formfield_callback = formfield_for_dbfield
        fields = [
            "featured",
            "show_in_directory",
        ]


class ProductRequestReviewForm(WagtailAdminModelForm):
    """Staff decision on a visitor's product request — routed through services."""

    class Meta:
        model = ProductRequest
        # Required so Wagtail widget overrides are applied.
        formfield_callback = formfield_for_dbfield
        fields = [
            "status",
            "staff_notes",
        ]

    def save(self, commit=True):
        product_request = super().save(commit=False)
        if commit:
            review_product_request(
                product_request,
                status=self.cleaned_data["status"],
                user=self.for_user,
                notes=self.cleaned_data.get("staff_notes", ""),
            )
        return product_request
