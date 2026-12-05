"""Staff dashboard reads for directory product requests."""

from .models import ProductRequest

OPEN_REQUESTS_LIMIT = 25


def open_product_request_count():
    return ProductRequest.objects.open().count()


def open_product_requests(limit=OPEN_REQUESTS_LIMIT):
    """Newest open requests as plain rows, so the template holds no rules."""
    requests = (
        ProductRequest.objects.open()
        .select_related("user")
        .order_by("-created_at")[:limit]
    )
    return [
        {
            "product_name": product_request.product_name,
            "category_name": product_request.category_text,
            "details": product_request.details,
            "requester": product_request.requester_display,
            "requester_email": product_request.guest_email,
            "created_at": product_request.created_at,
            "admin_url": f"/admin/product_request/edit/{product_request.pk}/",
        }
        for product_request in requests
    ]
