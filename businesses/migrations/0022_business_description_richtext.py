"""Business descriptions become rich text; existing plain text becomes paragraphs."""

import wagtail.fields
from django.db import migrations

from simudza.utils.richtext import richtext_to_text, text_to_richtext


def _convert(apps, convert):
    Business = apps.get_model("businesses", "Business")
    updates = []
    for business in Business.objects.exclude(description="").only("pk", "description"):
        converted = convert(business.description)
        if converted != business.description:
            business.description = converted
            updates.append(business)
    if updates:
        Business.objects.bulk_update(updates, ["description"], batch_size=200)


def wrap_plain_text(apps, schema_editor):
    """Wrap each blank-line-separated block of plain text in a paragraph."""
    _convert(apps, text_to_richtext)


def unwrap_to_plain_text(apps, schema_editor):
    """Back to plain text; any formatting added since is dropped."""
    _convert(apps, richtext_to_text)


class Migration(migrations.Migration):

    dependencies = [
        ("businesses", "0021_video_kinds"),
    ]

    operations = [
        migrations.AlterField(
            model_name="business",
            name="description",
            field=wagtail.fields.RichTextField(blank=True),
        ),
        migrations.RunPython(wrap_plain_text, unwrap_to_plain_text),
    ]
