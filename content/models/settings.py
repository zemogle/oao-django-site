"""Site-wide content: global settings (footer, 404 copy) and the main menu."""

from django.db import models
from django.db.models import SET_NULL
from wagtail import blocks
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseSiteSetting, register_setting
from wagtail.fields import StreamField
from wagtail.images import get_image_model_string
from wagtail.images.blocks import ImageChooserBlock
from wagtail.snippets.models import register_snippet

from content.blocks import LinkBlock


class NavigationChildBlock(blocks.StructBlock):
    """A second-level item. May link to a page, hold sub-links, or both."""

    label = blocks.CharBlock(required=False)
    link = LinkBlock(required=False)
    sub_links = blocks.ListBlock(LinkBlock(), required=False)


class NavigationItemBlock(blocks.StructBlock):
    label = blocks.CharBlock()
    link = LinkBlock(required=False)
    children = blocks.ListBlock(NavigationChildBlock(), required=False)

    class Meta:
        icon = "list-ul"
        label = "Menu item"


SOCIAL_NETWORKS = [
    ("facebook", "Facebook"),
    ("instagram", "Instagram"),
    ("linkedin", "LinkedIn"),
    ("youtube", "YouTube"),
]


@register_snippet
class NavigationMenu(models.Model):
    """The header navigation. Items with children become dropdown menus."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True, default="main")
    items = StreamField(
        [("item", NavigationItemBlock())],
        use_json_field=True,
        blank=True,
    )

    panels = [FieldPanel("name"), FieldPanel("slug"), FieldPanel("items")]

    def __str__(self):
        return self.name


@register_setting
class SiteSettings(BaseSiteSetting):
    """Footer, logos, social links and the 404 page copy."""

    logo = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    footer_logo = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    footer_about_heading = models.CharField(max_length=120, blank=True)
    footer_about_text = models.TextField(blank=True)
    footer_address = models.TextField(blank=True)
    footer_email = models.ForeignKey(
        "content.ContactEmail",
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    footer_partner_logos = StreamField(
        [
            (
                "logo",
                blocks.StructBlock(
                    [
                        ("image", ImageChooserBlock()),
                        ("alt_text", blocks.CharBlock(required=False)),
                        ("link", LinkBlock(required=False)),
                    ]
                ),
            )
        ],
        use_json_field=True,
        blank=True,
    )
    footer_link_groups = StreamField(
        [
            (
                "group",
                blocks.StructBlock(
                    [
                        ("title", blocks.CharBlock()),
                        ("links", blocks.ListBlock(LinkBlock())),
                    ]
                ),
            )
        ],
        use_json_field=True,
        blank=True,
    )
    social_links = StreamField(
        [
            (
                "social",
                blocks.StructBlock(
                    [
                        (
                            "network",
                            blocks.ChoiceBlock(choices=SOCIAL_NETWORKS),
                        ),
                        ("url", blocks.URLBlock()),
                    ]
                ),
            )
        ],
        use_json_field=True,
        blank=True,
    )
    copyright_text = models.CharField(max_length=255, blank=True)

    not_found_heading = models.CharField(max_length=32, default="404")
    not_found_title = models.CharField(max_length=160, blank=True)
    not_found_message = models.TextField(blank=True)
    not_found_note = models.TextField(
        blank=True, help_text="Short hint shown next to the arrow graphic."
    )
    not_found_fun_fact = models.TextField(blank=True)

    panels = [
        MultiFieldPanel(
            [FieldPanel("logo"), FieldPanel("footer_logo")], heading="Logos"
        ),
        MultiFieldPanel(
            [
                FieldPanel("footer_about_heading"),
                FieldPanel("footer_about_text"),
                FieldPanel("footer_address"),
                FieldPanel("footer_email"),
                FieldPanel("footer_partner_logos"),
                FieldPanel("footer_link_groups"),
                FieldPanel("social_links"),
                FieldPanel("copyright_text"),
            ],
            heading="Footer",
        ),
        MultiFieldPanel(
            [
                FieldPanel("not_found_heading"),
                FieldPanel("not_found_title"),
                FieldPanel("not_found_message"),
                FieldPanel("not_found_note"),
                FieldPanel("not_found_fun_fact"),
            ],
            heading="404 page",
        ),
    ]

    class Meta:
        verbose_name = "Site settings"
