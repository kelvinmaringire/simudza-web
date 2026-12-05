"""
Writes for directory product requests.

Every request — public form or staff decision — goes through here, so the
status, reviewer and resolution timestamp can only move together.
"""

from django.utils import timezone

from .models import ProductRequest, ProductRequestStatus


def create_product_request(
    *,
    product_name,
    category_text="",
    details="",
    user=None,
    guest_name="",
    guest_email="",
    ip_address=None,
):
    """Record a visitor's request for a product the directory does not carry."""
    return ProductRequest.objects.create(
        product_name=(product_name or "").strip(),
        category_text=(category_text or "").strip(),
        details=(details or "").strip(),
        user=user,
        guest_name=(guest_name or "").strip(),
        guest_email=(guest_email or "").strip(),
        ip_address=ip_address,
        status=ProductRequestStatus.OPEN,
    )


def review_product_request(product_request, *, status, user=None, notes=""):
    """Record a reviewer's decision. Never creates or edits a product."""
    if status not in ProductRequestStatus.values:
        raise ValueError(f"Unknown product request status: {status}")

    product_request.status = status
    product_request.staff_notes = notes or ""
    if status == ProductRequestStatus.OPEN:
        # Reopened: drop the earlier decision so the queue reads true.
        product_request.reviewed_by = None
        product_request.resolved_at = None
    else:
        product_request.reviewed_by = user
        product_request.resolved_at = timezone.now()

    product_request.save(
        update_fields=[
            "status",
            "staff_notes",
            "reviewed_by",
            "resolved_at",
            "updated_at",
        ]
    )
    return product_request
