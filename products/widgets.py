from django import forms

from simudza.utils.numbers import plain_decimal


class PlainDecimalInput(forms.NumberInput):
    """Number input that shows 1 instead of 1.00 (no trailing zeros)."""

    def format_value(self, value):
        if value is None or value == "":
            return super().format_value(value)
        return plain_decimal(value)
