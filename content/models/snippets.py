"""Snippets: reusable content that is shared across pages.

Snippets are managed in the Snippets menu of the Wagtail admin and are
referenced from StreamField blocks with SnippetChooserBlock.
"""

from datetime import date

from django.db import models
from django.db.models import PROTECT, SET_NULL
from wagtail.admin.panels import FieldPanel
from wagtail.fields import RichTextField
from wagtail.images import get_image_model_string
from wagtail.snippets.models import register_snippet

from content import api
from content.blocks import TAILWIND_BG_CHOICES


@register_snippet
class ContactEmail(models.Model):
    """A published address, e.g. the public enquiries mailbox."""

    name = models.CharField(
        max_length=120, help_text="Shown in the admin, e.g. 'General enquiries'."
    )
    email = models.EmailField()

    panels = [FieldPanel("name"), FieldPanel("email")]

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} <{self.email}>"


@register_snippet
class Collaborator(models.Model):
    """An organisation shown in the 'Collaborations' grid on the about page."""

    name = models.CharField(max_length=160)
    description = models.TextField()
    logo = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    logo_alt = models.CharField(max_length=255, blank=True)
    url = models.URLField()
    card_colour = models.CharField(
        max_length=32, choices=TAILWIND_BG_CHOICES, default="bg-blue-200"
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    panels = [
        FieldPanel("name"),
        FieldPanel("description"),
        FieldPanel("logo"),
        FieldPanel("logo_alt"),
        FieldPanel("url"),
        FieldPanel("card_colour"),
        FieldPanel("sort_order"),
    ]

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


@register_snippet
class CommitteeMember(models.Model):
    """A row in the steering committee table on the about page."""

    name = models.CharField(max_length=160)
    organisation = models.TextField()
    sort_order = models.PositiveSmallIntegerField(default=0)

    panels = [
        FieldPanel("name"),
        FieldPanel("organisation"),
        FieldPanel("sort_order"),
    ]

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


@register_snippet
class FAQEntry(models.Model):
    """One question and answer, used on the NOCs network and rules pages."""

    question = models.CharField(max_length=300)
    answer = RichTextField()
    sort_order = models.PositiveSmallIntegerField(default=0)

    panels = [
        FieldPanel("question"),
        FieldPanel("answer"),
        FieldPanel("sort_order"),
    ]

    class Meta:
        ordering = ["sort_order", "question"]
        verbose_name = "FAQ entry"
        verbose_name_plural = "FAQ entries"

    def __str__(self):
        return self.question


RESOURCE_TYPE_CHOICES = [
    ("Book", "Book"),
    ("E-book", "E-book"),
    ("Zine", "Zine"),
    ("Research paper", "Research paper"),
    ("Report", "Report"),
    ("Guide", "Guide"),
    ("Audio", "Audio"),
    ("Podcast", "Podcast"),
    ("Video", "Video"),
    ("Documentary", "Documentary"),
    ("Resource website", "Resource website"),
    ("Project website", "Project website"),
    ("Educational platform", "Educational platform"),
    ("Software tool", "Software tool"),
    ("Data visualization tool", "Data visualization tool"),
    ("3D resource", "3D resource"),
    ("Educational material", "Educational material"),
    ("Workshop material", "Workshop material"),
    ("Curriculum", "Curriculum"),
    ("Initiative", "Initiative"),
    ("Event", "Event"),
    ("Community project", "Community project"),
]


@register_snippet
class Resource(models.Model):
    """A link to an external book, tool, website or project."""

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    link = models.URLField()
    image = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    resource_type = models.CharField(
        max_length=64, choices=RESOURCE_TYPE_CHOICES, blank=True
    )
    access = models.CharField(
        max_length=16,
        choices=[("Free", "Free"), ("Not free", "Not free")],
        default="Free",
    )

    panels = [
        FieldPanel("title"),
        FieldPanel("description"),
        FieldPanel("link"),
        FieldPanel("image"),
        FieldPanel("resource_type"),
        FieldPanel("access"),
    ]

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


@register_snippet
class CalendarUpdateNotice(models.Model):
    """The 'More Information' card that appears on each global project page.

    Tokens filled per page: {subject} (see subject_pattern) and {email}
    (the contact address).
    """

    name = models.CharField(max_length=120, unique=True)
    title = models.CharField(max_length=120, default="More Information")
    body = RichTextField(
        help_text="Use {subject} for the update subject line and {email} for the contact address."
    )
    subject_pattern = models.CharField(
        max_length=200,
        default="{project} Calendar {year} - Update",
        help_text="{project} is the page's calendar name, {year} the current year.",
    )
    contact_email = models.ForeignKey(
        ContactEmail,
        null=True,
        blank=True,
        on_delete=PROTECT,
        related_name="+",
    )

    panels = [
        FieldPanel("name"),
        FieldPanel("title"),
        FieldPanel("body"),
        FieldPanel("subject_pattern"),
        FieldPanel("contact_email"),
    ]

    def __str__(self):
        return self.name

    def as_card(self, project_name):
        subject = self.subject_pattern.replace("{project}", project_name).replace(
            "{year}", str(date.today().year)
        )
        email = self.contact_email.email if self.contact_email else ""
        html = self.body.replace("{subject}", subject).replace("{email}", email)
        return api._card(
            self.title,
            html,
            anchor="more-information",
            full_width=True,
        )
