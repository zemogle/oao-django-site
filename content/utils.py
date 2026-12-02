from datetime import date

from django.utils.text import slugify


def slugify_anchor(text):
    """HTML id for a heading, e.g. 'Dark and Quiet Skies' -> 'dark-and-quiet-skies'."""
    return slugify(text or "")


def fill_year_tokens(text):
    """Replace the {year} token used in CMS copy with the current year."""
    return str(text).replace("{year}", str(date.today().year))
