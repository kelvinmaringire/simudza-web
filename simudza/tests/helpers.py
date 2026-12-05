"""Shared helpers for tests that post Wagtail admin forms."""

import json
import uuid


def draftail_value(text=""):
    """A rich text field's posted value, as the Draftail editor sends it."""
    blocks = []
    for line in text.split("\n\n") if text else []:
        blocks.append(
            {
                "key": uuid.uuid4().hex[:5],
                "type": "unstyled",
                "depth": 0,
                "text": line,
                "inlineStyleRanges": [],
                "entityRanges": [],
            }
        )
    return json.dumps({"blocks": blocks, "entityMap": {}})
