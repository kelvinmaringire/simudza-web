"""Public "request a product" form — open to guests, so spam-hardened."""

import re

from django import forms

INPUT_CLASS = "input input-bordered w-full"
TEXTAREA_CLASS = "textarea textarea-bordered w-full"

# A name has to carry at least one letter; "..." and "123" tell staff nothing.
_HAS_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)


class ProductRequestForm(forms.Form):
    product_name = forms.CharField(
        max_length=250,
        label="Product name",
        widget=forms.TextInput(
            attrs={
                "class": INPUT_CLASS,
                "placeholder": "e.g. Mazoe Orange Crush 2L",
                "autocomplete": "off",
            }
        ),
    )

    category_text = forms.CharField(
        required=False,
        max_length=150,
        label="Category",
        help_text="Optional — e.g. drinks, snacks, cleaning products, building materials.",
        widget=forms.TextInput(
            attrs={
                "class": INPUT_CLASS,
                "placeholder": "e.g. drinks",
                "autocomplete": "off",
            }
        ),
    )

    details = forms.CharField(
        required=False,
        max_length=1000,
        label="Anything else?",
        help_text="Brand, size, or where you have seen it on sale.",
        widget=forms.Textarea(
            attrs={
                "class": TEXTAREA_CLASS,
                "rows": 3,
                "placeholder": "Optional details for our team…",
            }
        ),
    )

    guest_name = forms.CharField(
        required=False,
        max_length=120,
        label="Your name",
        widget=forms.TextInput(attrs={"class": INPUT_CLASS}),
    )

    guest_email = forms.EmailField(
        required=False,
        label="Your email",
        help_text="Optional — only so our team can follow up with you.",
        widget=forms.EmailInput(attrs={"class": INPUT_CLASS}),
    )

    # Honeypot: real visitors never see it, so anything typed here is a bot.
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_product_name(self):
        name = (self.cleaned_data.get("product_name") or "").strip()
        if not _HAS_LETTER.search(name):
            raise forms.ValidationError(
                "Please tell us the name of the product you are looking for."
            )
        return name

    def is_honeypot_triggered(self):
        return bool((self.data.get("website") or "").strip())
