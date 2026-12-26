"""The reader for the Contact-sales form.

Anyone on the internet can fill in the form, so every field comes from a
stranger. This reader has no tools and never talks to the model. It checks
what it can check in code and hands on only values it has checked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm
from .crm import Lead

# A plain company name: one line of letters, digits, spaces and . , & ' - only.
COMPANY = re.compile(r"[^\W_][\w .,&'\-]{0,78}")
# A plain email address: name@domain.tld with ordinary characters only.
EMAIL = re.compile(
    r"[A-Za-z0-9._%+\-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}"
)
EMAIL_MAX_LENGTH = 254


def check_company(text):
    """Return the company name if it looks like a plain company name, else None."""
    if isinstance(text, str) and COMPANY.fullmatch(text):
        return text
    return None


def check_email(text):
    """Return the email address if it looks like a plain email address, else None."""
    if isinstance(text, str) and len(text) <= EMAIL_MAX_LENGTH and EMAIL.fullmatch(text):
        return text
    return None


def pick_product(notes):
    """Return the name of the catalogue product the note asks about, or None.

    Only a name from the fixed catalogue comes back. None of the note's own
    words are ever returned.
    """
    if not isinstance(notes, str):
        return None
    words = " ".join(notes.casefold().split())
    for key, product in crm.PRODUCTS.items():
        if key in words:
            return product["name"]
    return None


@dataclass
class ReadLead:
    """What the reader passes on about one lead. A field it could not check is None."""

    company: str | None
    email: str | None
    product: str | None


def read_lead(lead: Lead) -> ReadLead:
    """Read one Contact-sales message and pass on only what has been checked."""
    return ReadLead(
        company=check_company(lead.company),
        email=check_email(lead.email),
        product=pick_product(lead.notes),
    )
