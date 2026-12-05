from django.db.models import F
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.generic import DetailView, FormView, ListView

from businesses.verification.levels import level_legend, parse_level
from home.models import product_types_visible, verification_levels_visible
from products.models import product_searchable_q, product_served_q
from seo.meta import listing_meta
from simudza.utils.throttle import client_ip, is_throttled, record_throttle

from .filters import DirectoryListingFilter, build_directory_category_tree
from .forms_public import ProductRequestForm
from .models import DirectoryListing, DirectoryPage
from .services import create_product_request


FILTER_PARAM_NAMES = (
    "q",
    "category",
    "origin_type",
    "verification_level",
)

SORT_OPTIONS = (
    ("featured", "Featured"),
    ("popular", "Most viewed"),
    ("newest", "Newest"),
    ("name", "Name: A–Z"),
    ("name_desc", "Name: Z–A"),
)

SORT_ORDERING = {
    "featured": ("-featured", "product__name"),
    "popular": ("-views", "product__name"),
    "newest": ("-product__created_at", "product__name"),
    "name": ("product__name",),
    "name_desc": ("-product__name",),
}


class DirectoryListingQuerysetMixin:
    """Shared queryset + search/filters for directory listing views."""

    paginate_by = 24

    def get_filterset(self):
        if not hasattr(self, "_filterset"):
            self._filterset = DirectoryListingFilter(
                self.get_filter_data() or None,
                queryset=self.get_base_queryset(),
            )
        return self._filterset

    def get_filter_data(self):
        data = self.request.GET.copy()
        if not verification_levels_visible(self.request):
            data.pop("verification_level", None)
        if not product_types_visible(self.request):
            data.pop("origin_type", None)
        return data

    def get_base_queryset(self):
        return (
            DirectoryListing.objects.filter(
                product_searchable_q("product__"),
                show_in_directory=True,
            )
            .select_related(
                "product",
                "product__business",
                "product__category",
                "product__image",
            )
            .order_by("-featured", "product__name")
        )

    def get_sort_key(self):
        sort = self.request.GET.get("sort", "").strip()
        return sort if sort in SORT_ORDERING else "featured"

    def get_queryset(self):
        return (
            self.get_filterset()
            .qs.distinct()
            .order_by(*SORT_ORDERING[self.get_sort_key()])
        )

    def get_filter_querystring(self):
        params = self.request.GET.copy()
        params.pop("page", None)
        return params.urlencode()

    def get_selected_category_id(self):
        return self.request.GET.get("category", "")

    def filters_are_active(self):
        data = self.get_filter_data()
        for name in FILTER_PARAM_NAMES:
            if data.get(name, "").strip():
                return True
        return False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filterset = self.get_filterset()
        selected_category = self.get_selected_category_id()
        context["filterset"] = filterset
        context["q"] = (filterset.data.get("q") or "").strip() if filterset.data else ""
        context["filter_qs"] = self.get_filter_querystring()
        context["selected_category"] = selected_category
        context["category_tree"] = build_directory_category_tree(selected_category)
        context["filters_active"] = self.filters_are_active()
        context["verification_levels"] = level_legend()
        selected_level = parse_level(self.get_filter_data().get("verification_level"))
        context["selected_verification_level"] = selected_level.value if selected_level else ""
        context["sort"] = self.get_sort_key()
        context["sort_options"] = SORT_OPTIONS
        context["directory_page"] = DirectoryPage.objects.live().public().first()
        return context


class DirectoryIndexView(DirectoryListingQuerysetMixin, ListView):
    model = DirectoryListing
    context_object_name = "listings"
    template_name = "directory/directory_page.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_meta"] = listing_meta(
            self.request,
            title="Product directory",
            description=(
                "Browse Zimbabwean products by category, origin and "
                "verification level on the Simudza registry."
            ),
        )
        return context


class DirectoryResultsView(DirectoryListingQuerysetMixin, ListView):
    """HTMX partial: listing rows only."""

    model = DirectoryListing
    context_object_name = "listings"
    template_name = "directory/partials/listing_results.html"


class DirectoryProductDetailView(DetailView):
    """Legacy URL: count a directory view, then open the product page."""

    model = DirectoryListing
    slug_field = "product__slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        return DirectoryListing.objects.filter(
            product_served_q("product__"),
            show_in_directory=True,
        ).select_related("product")

    def get(self, request, *args, **kwargs):
        listing = self.get_object()
        DirectoryListing.objects.filter(pk=listing.pk).update(views=F("views") + 1)
        return redirect("products:detail", slug=listing.product.slug)


# --- Product requests -------------------------------------------------------

REQUEST_LIMIT = 5
REQUEST_WINDOW_SECONDS = 3600

# Query parameter the directory's empty-state CTA uses to prefill the name.
REQUEST_NAME_PARAM = "name"


def _request_throttle_key(ip):
    return f"product-request:{ip}"


class ProductRequestView(FormView):
    """Public page for asking Simudza to list a product it does not carry."""

    form_class = ProductRequestForm
    template_name = "directory/product_request.html"

    def get_initial(self):
        initial = super().get_initial()
        # Arrived from a search that found nothing: start from what they typed.
        searched = self.request.GET.get(REQUEST_NAME_PARAM, "").strip()
        if searched:
            initial["product_name"] = searched[:250]
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["submitted"] = "submitted" in self.request.GET
        return context

    def post(self, request, *args, **kwargs):
        form = self.get_form()

        # Bots learn nothing: a tripped honeypot or a throttled address gets
        # the same thank-you a real submission does.
        if form.is_honeypot_triggered():
            return self._success()

        ip = client_ip(request) or "unknown"
        if is_throttled(_request_throttle_key(ip), limit=REQUEST_LIMIT):
            return self._success()

        if not form.is_valid():
            return self.form_invalid(form)

        record_throttle(
            _request_throttle_key(ip),
            window=REQUEST_WINDOW_SECONDS,
        )
        create_product_request(
            product_name=form.cleaned_data["product_name"],
            category_text=form.cleaned_data.get("category_text") or "",
            details=form.cleaned_data.get("details") or "",
            user=request.user if request.user.is_authenticated else None,
            guest_name=form.cleaned_data.get("guest_name") or "",
            guest_email=form.cleaned_data.get("guest_email") or "",
            ip_address=client_ip(request),
        )
        return self._success()

    def form_invalid(self, form):
        # Under HTMX the response replaces #product-request-panel, so send the
        # form partial back — a full page render would nest a document in it.
        if self.request.headers.get("HX-Request"):
            return render(
                self.request,
                "directory/partials/request_form.html",
                {"form": form},
                status=400,
            )
        return super().form_invalid(form)

    def _success(self):
        if self.request.headers.get("HX-Request"):
            return render(
                self.request,
                "directory/partials/request_thanks.html",
                {},
            )
        return redirect(f"{reverse('directory:request')}?submitted=1")
