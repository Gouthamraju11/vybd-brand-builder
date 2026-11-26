"""Structured brief fields, as vybd-agent reads and writes them.

The agent keeps a flat brief ({section: text | [text]}). Here a field maps to a brain section,
with one alias: the agent's `product_price` is the brain's `product` section (challenge
`product_price` writes there), and run proposals for `product` or `price` read back as it.
Sections the brain doesn't know (`name_directions`, `open_questions`) are stored as-is and show
under "Other".
"""

from __future__ import annotations

from brain import BriefView

FIELD_SECTION_ALIASES: dict[str, str] = {"product_price": "product"}
SECTION_FIELD_ALIASES: dict[str, str] = {"product": "product_price", "price": "product_price"}

FieldValue = str | list[str]
REJECTION_PREFIX = 'Rejected suggestion "'


def section_for(field: str) -> str:
    return FIELD_SECTION_ALIASES.get(field, field)


def field_for(section: str) -> str:
    return SECTION_FIELD_ALIASES.get(section, section)


def values_of(value: FieldValue | None) -> list[str]:
    if value is None:
        return []
    items = [value] if isinstance(value, str) else list(value)
    return [v.strip() for v in items if isinstance(v, str) and v.strip()]


def brief_fields(brief: BriefView) -> dict[str, FieldValue]:
    """Accepted claims per field: a string for one claim, a list for several."""
    grouped: dict[str, list[str]] = {}
    for sec in brief.sections + brief.other:
        # Rejected-proposal reasons live in the brain as claims; they aren't brief content.
        texts = [c.text for c in sec.claims if not c.text.startswith(REJECTION_PREFIX)]
        if texts:
            grouped.setdefault(field_for(sec.key), []).extend(texts)
    return {k: v[0] if len(v) == 1 else v for k, v in grouped.items()}
