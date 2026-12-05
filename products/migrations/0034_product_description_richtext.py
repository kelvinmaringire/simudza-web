"""Product descriptions become rich text; existing plain text becomes paragraphs."""

import wagtail.fields
from django.db import migrations

from simudza.utils.richtext import richtext_to_text, text_to_richtext


def _convert(apps, convert):
    Product = apps.get_model("products", "Product")
    updates = []
    for product in Product.objects.exclude(description="").only("pk", "description"):
        converted = convert(product.description)
        if converted != product.description:
            product.description = converted
            updates.append(product)
    if updates:
        Product.objects.bulk_update(updates, ["description"], batch_size=200)


def wrap_plain_text(apps, schema_editor):
    """Wrap each blank-line-separated block of plain text in a paragraph."""
    _convert(apps, text_to_richtext)


def unwrap_to_plain_text(apps, schema_editor):
    """Back to plain text; any formatting added since is dropped."""
    _convert(apps, richtext_to_text)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0033_ensure_marketplace_variants"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="description",
            field=wagtail.fields.RichTextField(blank=True),
        ),
        migrations.RunPython(wrap_plain_text, unwrap_to_plain_text),
    ]
