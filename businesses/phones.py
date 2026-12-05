"""Turn the free-text ``Business.phone`` field into dialable numbers.

Zimbabwean businesses print their numbers the way they are stored here: several
numbers in one string, sharing a country or area code, separated by commas or a
second ``+``, and abbreviated with a slash — ``+263 (0242) 753751/8`` means
753751 and 753758, ``+263 242 662 406/399`` means 662 406 and 662 399.

A ``tel:`` link needs one unambiguous number, so the registry parses the raw
text once, here, and every surface (directory, marketplace, dashboard, exports)
renders the parsed result instead of the raw field.
"""

import re
from dataclasses import dataclass

# Simudza is a Zimbabwean registry: numbers typed in local trunk form
# ("0242 753751") are Zimbabwean unless they carry their own country code.
DEFAULT_COUNTRY_CODE = "263"

# One number per chunk: split on commas, semicolons, newlines, pipes, a spelled
# out "or"/"and", and before a "+" that starts the next number.
_CHUNK_SPLIT = re.compile(
    r"[,;\n|]+|\s+(?:or|and|&)\s+|\s+(?=\+)",
    re.IGNORECASE,
)

# Digit runs, flagged when parenthesised (a parenthesised run is an area code
# written in trunk form, e.g. "(0242)", so its leading 0 is dropped).
_DIGIT_RUN = re.compile(r"\((\d+)\)|(\d+)")

# A tail after a slash is an abbreviation only while it is shorter than this;
# anything longer is a number in its own right ("0772 123 456/0242 700 000").
MAX_SUFFIX_DIGITS = 5

MIN_DIGITS = 6
MAX_DIGITS = 15  # E.164


@dataclass(frozen=True)
class PhoneNumber:
    """One dialable number: ``e164`` for the href, ``display`` for the label."""

    e164: str
    display: str

    def __str__(self):
        return self.display


def _digits(text):
    """Digits of one part, dropping the trunk 0 of a parenthesised area code."""
    out = []
    for parenthesised, bare in _DIGIT_RUN.findall(text):
        run = parenthesised or bare
        if parenthesised:
            run = run.lstrip("0")
        out.append(run)
    return "".join(out)


def _is_abbreviation(digits, part, previous):
    """True for the ``/8`` in ``753751/8``: a short tail reusing the last number."""
    return (
        bool(previous)
        and "+" not in part
        and len(digits) <= MAX_SUFFIX_DIGITS
        and len(digits) < len(previous)
    )


def _expand(previous, suffix):
    """``753751`` + ``8`` -> ``753758``: the tail replaces the last digits."""
    return previous[: len(previous) - len(suffix)] + suffix


def _full_number(digits, part, previous):
    """Complete one number, borrowing the country or area code where it is implied."""
    if "+" in part:
        return digits
    if digits.startswith("0"):
        # Trunk form ("0242 …") or an international prefix ("00263 …").
        return DEFAULT_COUNTRY_CODE + digits.lstrip("0")
    if previous and len(digits) < len(previous):
        # Written out in full earlier, then shortened ("…753751/8, 753741").
        return previous[: len(previous) - len(digits)] + digits
    return DEFAULT_COUNTRY_CODE + digits


def _format_display(digits, typed=None):
    """``263242753751`` -> ``+263 242 753 751``.

    Numbers outside Zimbabwe keep the spacing they were typed with, since the
    country code's length — and so where the groups fall — is unknown here.
    """
    if not digits.startswith(DEFAULT_COUNTRY_CODE):
        return (typed or "").strip() or f"+{digits}"
    national = digits[len(DEFAULT_COUNTRY_CODE) :]
    groups = []
    while len(national) > 3:
        national, group = national[:-3], national[-3:]
        groups.insert(0, group)
    if national:
        groups.insert(0, national)
    return " ".join([f"+{DEFAULT_COUNTRY_CODE}", *groups])


def parse_phone_numbers(raw):
    """Parse the raw phone field into ordered, deduplicated ``PhoneNumber``s."""
    if not raw:
        return []

    numbers = []
    seen = set()
    previous = ""

    def add(digits, typed):
        if not MIN_DIGITS <= len(digits) <= MAX_DIGITS or digits in seen:
            return False
        seen.add(digits)
        numbers.append(
            PhoneNumber(e164=f"+{digits}", display=_format_display(digits, typed))
        )
        return True

    for chunk in _CHUNK_SPLIT.split(raw):
        for index, part in enumerate(chunk.split("/")):
            part = part.strip()
            digits = _digits(part)
            if not digits:
                continue
            if index and _is_abbreviation(digits, part, previous):
                add(_expand(previous, digits), None)
                continue
            full = _full_number(digits, part, previous)
            add(full, part)
            if len(full) >= MIN_DIGITS:
                previous = full

    return numbers


def primary_phone_number(raw):
    """The number a single Call button dials, or None when the field has none."""
    numbers = parse_phone_numbers(raw)
    return numbers[0] if numbers else None
