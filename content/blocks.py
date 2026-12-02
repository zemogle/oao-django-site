"""StreamField blocks shared by all OAO page models.

Each block corresponds to a component of the legacy Next.js site (the
component name is noted in each docstring).

Two kinds of block exist:

* CMS blocks hold their content in the database (copy, images, links).
* API blocks (``Api*``) only record *where* API data appears on a page.
  The data itself is fetched at render time from api.iauoutreach.org by
  ``content.api`` using the same endpoints and parameters as before.
"""

from wagtail import blocks
from wagtail.images.blocks import ImageChooserBlock
from wagtail.snippets.blocks import SnippetChooserBlock

from content import api
from content.utils import slugify_anchor

CARD_TYPES = [
    ("primary", "Primary (dark card)"),
    ("secondary", "Secondary (white card)"),
    ("transparent", "Transparent"),
]
PARALLAX_SIZES = [
    ("xs", "Extra small"),
    ("sm", "Small"),
    ("md", "Medium"),
    ("lg", "Large"),
    ("xl", "Full screen"),
    ("auto", "Auto height"),
]
TAILWIND_BG_CHOICES = [
    ("bg-blue-200", "Blue 200"),
    ("bg-blue-300", "Blue 300"),
    ("bg-blue-400", "Blue 400"),
    ("bg-blue-500", "Blue 500"),
]
RESOURCE_STYLES = {
    "research": {
        "label": "Research & Documents",
        "icon": "book",
        "color": "text-primary-main",
        "background": "bg-blue-100",
    },
    "events": {
        "label": "Amazing Events & Initiatives",
        "icon": "star",
        "color": "text-yellow-500",
        "background": "bg-yellow-100",
    },
    "education": {
        "label": "Educational Resources",
        "icon": "graduation-cap",
        "color": "text-purple-700",
        "background": "bg-purple-100",
    },
}


def image_url(image):
    return image.file.url if image else ""


class LinkValue(blocks.StructValue):
    """A link that points either at a CMS page or at an external URL."""

    @property
    def href(self):
        page = self.get("page")
        if page:
            return page.url or ""
        return self.get("url") or ""

    @property
    def target(self):
        return "_blank" if self.get("open_in_new_tab") else "_self"


class LinkBlock(blocks.StructBlock):
    label = blocks.CharBlock(required=False)
    page = blocks.PageChooserBlock(required=False)
    url = blocks.CharBlock(
        required=False,
        help_text="External URL or path. Used when no page is chosen.",
    )
    open_in_new_tab = blocks.BooleanBlock(required=False)

    class Meta:
        icon = "link"
        label = "Link"
        value_class = LinkValue


class SectionHeadingBlock(blocks.StructBlock):
    """Section title with optional anchor and introduction (h2 + copy)."""

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(
        required=False,
        help_text="Optional HTML id, used by in-page links and the table of contents.",
    )
    text = blocks.RichTextBlock(required=False)

    class Meta:
        icon = "title"
        label = "Section heading"
        template = "content/blocks/section_heading.html"


class ContentCardBlock(blocks.StructBlock):
    """Legacy ``ContentCard`` component."""

    anchor_id = blocks.CharBlock(required=False)
    title = blocks.CharBlock(required=False)
    text = blocks.RichTextBlock(required=False)
    card_type = blocks.ChoiceBlock(choices=CARD_TYPES, default="secondary")
    two_columns = blocks.BooleanBlock(required=False)
    full_width = blocks.BooleanBlock(required=False)
    image = ImageChooserBlock(required=False)
    image_alt = blocks.CharBlock(required=False)
    image_caption = blocks.CharBlock(required=False)
    link = LinkBlock(required=False)

    class Meta:
        icon = "doc-full"
        label = "Content card"
        template = "content/blocks/content_card.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["card"] = {
            "anchor": value["anchor_id"] or slugify_anchor(value["title"]),
            "title": value["title"],
            "html": str(value["text"] or ""),
            "card_type": value["card_type"],
            "two_columns": value["two_columns"],
            "full_width": value["full_width"],
            "image_url": image_url(value["image"]),
            "image_alt": value["image_alt"],
            "image_caption": value["image_caption"],
            "link_href": value["link"].href,
            "link_label": value["link"]["label"],
            "link_target": value["link"].target,
        }
        return context


class ParallaxBlock(blocks.StructBlock):
    """Legacy ``Parallax`` component: full-bleed background with a title."""

    title = blocks.CharBlock(required=True)
    subtitle = blocks.CharBlock(required=False)
    image = ImageChooserBlock(required=True)
    caption = blocks.CharBlock(required=False)
    size = blocks.ChoiceBlock(choices=PARALLAX_SIZES, default="lg")
    show_animation = blocks.BooleanBlock(required=False)
    link = LinkBlock(required=False)

    class Meta:
        icon = "image"
        label = "Parallax banner"
        template = "content/blocks/parallax.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["parallax"] = {
            "title": value["title"],
            "subtitle": value["subtitle"],
            "size": value["size"],
            "image_url": image_url(value["image"]),
            "caption": value["caption"],
            "show_animation": value["show_animation"],
            "link_href": value["link"].href,
            "link_label": value["link"]["label"],
        }
        return context


class ImageLinkBlock(blocks.StructBlock):
    """Clickable banner image with a separate mobile version.

    Legacy: the ``BackgroundImg`` cards wrapped in a ``Link``.
    """

    desktop_image = ImageChooserBlock(required=True)
    mobile_image = ImageChooserBlock(required=False)
    alt_text = blocks.CharBlock(required=False)
    link = LinkBlock(required=True)

    class Meta:
        icon = "link"
        label = "Image link banner"
        template = "content/blocks/image_link.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["banner"] = {
            "href": value["link"].href,
            "target": value["link"].target,
            "image_url": image_url(value["desktop_image"]),
            "mobile_image_url": image_url(value["mobile_image"])
            or image_url(value["desktop_image"]),
            "alt": value["alt_text"],
        }
        return context


class BackgroundImageBlock(blocks.StructBlock):
    """Legacy ``BackgroundImg`` with a title, plus an optional paragraph."""

    title = blocks.CharBlock(required=False)
    text = blocks.TextBlock(required=False)
    image = ImageChooserBlock(required=True)
    caption = blocks.CharBlock(required=False)

    class Meta:
        icon = "image"
        label = "Background image"
        template = "content/blocks/background_image.html"


class FeatureCalloutBlock(blocks.StructBlock):
    """Legacy call-out panels: the astronomers programme and the fellowship."""

    heading = blocks.CharBlock(required=True)
    text = blocks.TextBlock(required=False)
    image = ImageChooserBlock(required=False)
    image_alt = blocks.CharBlock(required=False)
    link = LinkBlock(required=False)
    animated = blocks.BooleanBlock(
        required=False, help_text="Adds the star field and comet animation."
    )
    theme = blocks.ChoiceBlock(
        choices=[("dark", "Dark"), ("primary", "Primary blue")],
        default="dark",
    )

    class Meta:
        icon = "pick"
        label = "Feature call-out"
        template = "content/blocks/feature_callout.html"


class ShortcutCardsBlock(blocks.StructBlock):
    """Legacy ``WindowSpace``: a row of coloured shortcut cards."""

    items = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("title", blocks.CharBlock()),
                ("description", blocks.TextBlock(required=False)),
                (
                    "background",
                    blocks.ChoiceBlock(
                        choices=TAILWIND_BG_CHOICES, default="bg-blue-200"
                    ),
                ),
                ("link", LinkBlock()),
            ]
        )
    )

    class Meta:
        icon = "grip"
        label = "Shortcut cards"
        template = "content/blocks/shortcut_cards.html"


class FAQBlock(blocks.StructBlock):
    """Legacy ``FAQList`` and the FAQ section of the rules page."""

    heading = blocks.CharBlock(required=False)
    anchor_id = blocks.CharBlock(required=False)
    entries = blocks.ListBlock(SnippetChooserBlock("content.FAQEntry"))

    class Meta:
        icon = "help"
        label = "FAQ list"
        template = "content/blocks/faq.html"


class ImageCardGridBlock(blocks.StructBlock):
    """Legacy ``ImageGridsSection`` / ``ImageCard`` grids."""

    heading = blocks.CharBlock(required=False)
    description = blocks.TextBlock(required=False)
    items = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("title", blocks.CharBlock()),
                ("image", ImageChooserBlock(required=True)),
                ("alt_text", blocks.CharBlock(required=False)),
                ("link", LinkBlock(required=False)),
                (
                    "hide_title",
                    blocks.BooleanBlock(
                        required=False,
                        help_text="Show the image only, without the visible title.",
                    ),
                ),
            ]
        )
    )

    class Meta:
        icon = "grip"
        label = "Image card grid"
        template = "content/blocks/image_card_grid.html"


class IdeaCardsBlock(blocks.StructBlock):
    """Legacy dark-background card grid used on the rules page."""

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)
    intro = blocks.RichTextBlock(required=False)
    ideas = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("title", blocks.CharBlock()),
                ("description", blocks.TextBlock()),
            ]
        )
    )

    class Meta:
        icon = "list-ul"
        label = "Idea cards"
        template = "content/blocks/idea_cards.html"


class GroupCardsBlock(blocks.StructBlock):
    """Legacy working-group cards on the professional development page."""

    heading = blocks.CharBlock(required=False)
    text = blocks.RichTextBlock(required=False)
    groups = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("name", blocks.CharBlock()),
                ("image", ImageChooserBlock(required=False)),
                ("description", blocks.RichTextBlock()),
                (
                    "apply_url",
                    blocks.CharBlock(
                        required=False,
                        help_text="Leave blank to hide the Apply button.",
                    ),
                ),
            ]
        )
    )

    class Meta:
        icon = "group"
        label = "Working group cards"
        template = "content/blocks/group_cards.html"


class ResourceCarouselBlock(blocks.StructBlock):
    """Legacy ``ResourcesCarrousel`` with a category style."""

    category = blocks.ChoiceBlock(
        choices=[(key, style["label"]) for key, style in RESOURCE_STYLES.items()]
    )
    resources = blocks.ListBlock(SnippetChooserBlock("content.Resource"))

    class Meta:
        icon = "folder-open-1"
        label = "Resource carousel"
        template = "content/blocks/resource_carousel.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["style"] = RESOURCE_STYLES[value["category"]]
        return context


class CollaboratorGridBlock(blocks.StructBlock):
    """Legacy ``InfoGrid`` of collaborating organisations."""

    heading = blocks.CharBlock(required=True)
    text = blocks.TextBlock(required=False)
    collaborators = blocks.ListBlock(SnippetChooserBlock("content.Collaborator"))

    class Meta:
        icon = "group"
        label = "Collaborators grid"
        template = "content/blocks/collaborator_grid.html"


class CommitteeTableBlock(blocks.StructBlock):
    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)
    members = blocks.ListBlock(SnippetChooserBlock("content.CommitteeMember"))

    class Meta:
        icon = "table"
        label = "Committee table"
        template = "content/blocks/committee_table.html"


class PartnerSpotlightBlock(blocks.StructBlock):
    """Legacy partner card paired with a photo (about page)."""

    title = blocks.CharBlock(required=True)
    text = blocks.TextBlock(required=True)
    logo = ImageChooserBlock(required=False)
    logo_alt = blocks.CharBlock(required=False)
    logo_link = blocks.URLBlock(required=False)
    logo_link_label = blocks.CharBlock(required=False)
    photo = ImageChooserBlock(required=False)
    photo_alt = blocks.CharBlock(required=False)
    card_side = blocks.ChoiceBlock(
        choices=[("left", "Card on the left"), ("right", "Card on the right")],
        default="left",
    )
    card_theme = blocks.ChoiceBlock(
        choices=[("light", "White card"), ("dark", "Blue card")],
        default="light",
    )

    class Meta:
        icon = "site"
        label = "Partner spotlight"
        template = "content/blocks/partner_spotlight.html"


class InfoCardBlock(blocks.StructBlock):
    """Legacy contact cards: location text and a list of email addresses."""

    heading = blocks.CharBlock(required=True)
    subheading = blocks.CharBlock(required=False)
    text = blocks.RichTextBlock(required=False)
    emails = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("label", blocks.CharBlock()),
                ("email", SnippetChooserBlock("content.ContactEmail")),
            ]
        ),
        required=False,
    )

    class Meta:
        icon = "mail"
        label = "Info card"
        template = "content/blocks/info_card.html"


class MapEmbedBlock(blocks.StructBlock):
    title = blocks.CharBlock(required=True)
    embed_url = blocks.URLBlock(
        required=True,
        help_text="The src URL from Google Maps' 'Embed a map' code.",
    )

    class Meta:
        icon = "site"
        label = "Map embed"
        template = "content/blocks/map_embed.html"


class WorldRegionsBlock(blocks.StructBlock):
    """Legacy ``WorldRegions``: region buttons that link to the region pages."""

    heading = blocks.CharBlock(required=True)
    regions = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("name", blocks.CharBlock()),
                (
                    "slug",
                    blocks.CharBlock(
                        help_text="Must match the NOCs region page slug and the OAO API region slug."
                    ),
                ),
            ]
        )
    )

    class Meta:
        icon = "globe"
        label = "World regions"
        template = "content/blocks/world_regions.html"


class MissionPanelBlock(blocks.StructBlock):
    """Legacy mission and vision panel on the about page."""

    items = blocks.ListBlock(
        blocks.StructBlock(
            [
                ("title", blocks.CharBlock()),
                ("text", blocks.TextBlock()),
            ]
        )
    )

    class Meta:
        icon = "pick"
        label = "Mission panel"
        template = "content/blocks/mission_panel.html"


class YouTubePlaylistBlock(blocks.StructBlock):
    """Legacy ``VideoPlayer``: playlist fetched from the YouTube Data API."""

    heading = blocks.CharBlock(required=False)
    anchor_id = blocks.CharBlock(required=False)
    playlist_id = blocks.CharBlock(required=True)

    class Meta:
        icon = "media"
        label = "YouTube playlist"
        template = "content/blocks/youtube_playlist.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["videos"] = api.get_youtube_videos(value["playlist_id"])
        return context


class ApiItemsBlock(blocks.StructBlock):
    """Shows a slice of the API ``items`` list for this page's page_type.

    The legacy pages split the list into parts (for example items 0-1 at
    the top, 2-5 after the gallery, and the rest at the bottom). Each part
    is one block. Items are rendered according to their ``section_type``.
    """

    start = blocks.IntegerBlock(
        default=0, min_value=0, help_text="First item index (0-based)."
    )
    end = blocks.IntegerBlock(
        required=False,
        min_value=1,
        help_text="Index after the last item. Leave empty for 'until the end'.",
    )

    class Meta:
        icon = "download"
        label = "API items (from OAO API)"
        template = "content/blocks/api_items.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        page = parent_context["page"]
        items = api.get_items(page.api_page_type)
        end = value["end"]
        views = [api.item_view(item) for item in items[value["start"] : end]]
        context["item_views"] = [view for view in views if view]
        return context


class ApiGalleryBlock(blocks.StructBlock):
    """Gallery from the API ``carrousels`` list for this page's page_type."""

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)
    text = blocks.TextBlock(required=False)

    class Meta:
        icon = "image"
        label = "API image gallery"
        template = "content/blocks/api_gallery.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        page = parent_context["page"]
        context["gallery"] = [
            {
                "src": image.get("image_url") or "",
                "caption": image.get("caption") or "",
                "alt": image.get("description")
                or f"Image {image.get('id')} for {page.title}",
            }
            for image in api.get_carrousel(page.api_page_type)
            if image.get("image_url")
        ]
        return context


class ApiActivitiesBlock(blocks.StructBlock):
    """Activity cards from the API ``activities`` list for this page's page_type."""

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)

    class Meta:
        icon = "list-ul"
        label = "API activities (from OAO API)"
        template = "content/blocks/api_activities.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        page = parent_context["page"]
        context["activities"] = api.get_activities(page.api_page_type)
        return context


class ApiGlobalCommunityBlock(blocks.StructBlock):
    """Legacy ``GlobalCommunityGrid``: image tiles from the API."""

    heading = blocks.CharBlock(required=True)
    text = blocks.TextBlock(required=False)

    class Meta:
        icon = "image"
        label = "API global community grid"
        template = "content/blocks/api_global_community.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["tiles"] = api.get_global_community()
        return context


class ApiTeamBlock(blocks.StructBlock):
    """Team members from the API ``members_oao`` list."""

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)
    text = blocks.TextBlock(required=False)

    class Meta:
        icon = "user"
        label = "API team members (from OAO API)"
        template = "content/blocks/api_team.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["members"] = api.get_members()
        return context


class ApiProjectsBlock(blocks.StaticBlock):
    """Project cards from the API ``projects`` list (public engagement)."""

    class Meta:
        icon = "doc-full"
        label = "API project cards (from OAO API)"
        admin_text = "Shows every project from the OAO API."
        template = "content/blocks/api_projects.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["cards"] = [api.project_card(project) for project in api.get_projects()]
        return context


class ApiRegionDirectoryBlock(blocks.StaticBlock):
    """Country directory for the region page, from the API ``regions/<slug>``."""

    class Meta:
        icon = "list-ul"
        label = "API country directory (from OAO API)"
        admin_text = "Uses this region page's slug to load the countries."
        template = "content/blocks/api_region_directory.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        page = parent_context["page"]
        context["region_name"] = page.title
        context["rows"] = api.region_directory_rows(page.slug)
        return context


class ApiEventsBlock(blocks.StructBlock):
    """Filterable event list from the API ``events`` endpoint.

    Filters are plain GET parameters (country, event_type, categories,
    page), so the list works without client-side JavaScript.
    """

    heading = blocks.CharBlock(required=True)
    anchor_id = blocks.CharBlock(required=False)

    class Meta:
        icon = "date"
        label = "API events listing (from OAO API)"
        template = "content/blocks/api_events.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        request = parent_context["request"]
        page = parent_context["page"]
        context.update(
            api.events_listing(request, per_page=getattr(page, "events_per_page", 18))
        )
        return context


class ApiEventMapBlock(blocks.StaticBlock):
    """Current-year events for the map page, from the API ``events`` endpoint."""

    class Meta:
        icon = "site"
        label = "API events map (from OAO API)"
        admin_text = "Lists the current year's events and their coordinates."
        template = "content/blocks/api_event_map.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["events"] = api.map_events()
        return context


class TableOfContentsBlock(blocks.StaticBlock):
    """Legacy collapsible 'Content' list, built from the other blocks."""

    class Meta:
        icon = "list-ul"
        label = "Table of contents"
        admin_text = "Generated automatically from section headings on this page."
        template = "content/blocks/table_of_contents.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["entries"] = table_of_contents_entries(parent_context["page"])
        return context


class CalendarNoticeBlock(blocks.StructBlock):
    """Legacy 'More Information' card on the global project pages.

    The standard wording lives in the CalendarUpdateNotice snippet. The
    {project}, {year}, {subject} and {email} tokens are filled per page.
    """

    calendar_name = blocks.CharBlock(
        help_text="Project name used in the update subject, e.g. 'Dark and Quiet Skies'."
    )
    notice = SnippetChooserBlock("content.CalendarUpdateNotice")

    class Meta:
        icon = "date"
        label = "Calendar update notice"
        template = "content/blocks/calendar_notice.html"

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["card"] = value["notice"].as_card(value["calendar_name"])
        return context


def table_of_contents_entries(page):
    """Anchors that appear on the page, in order, for the 'Content' list.

    Only blocks with an explicit anchor_id are listed, so editors control
    which headings appear in the table of contents.
    """
    entries = []
    for child in page.body:
        block_type = child.block_type
        value = child.value
        if block_type in ("content_card", "section_heading", "faq", "idea_cards"):
            label = value.get("title") or value.get("heading")
            if label and value.get("anchor_id"):
                entries.append({"label": label, "anchor": value["anchor_id"]})
        elif block_type == "api_activities" and value.get("anchor_id"):
            entries.append({"label": value["heading"], "anchor": value["anchor_id"]})
        elif block_type == "api_items":
            for item in api.get_items(page.api_page_type)[
                value["start"] : value["end"]
            ]:
                if item.get("section_type") == 1 and item.get("id_title"):
                    entries.append(
                        {"label": item.get("title"), "anchor": item["id_title"]}
                    )
    return entries


CMS_BLOCKS = [
    ("rich_text", blocks.RichTextBlock(label="Text")),
    ("section_heading", SectionHeadingBlock()),
    ("content_card", ContentCardBlock()),
    ("parallax", ParallaxBlock()),
    ("image_link", ImageLinkBlock()),
    ("background_image", BackgroundImageBlock()),
    ("feature_callout", FeatureCalloutBlock()),
    ("shortcut_cards", ShortcutCardsBlock()),
    ("faq", FAQBlock()),
    ("image_card_grid", ImageCardGridBlock()),
    ("idea_cards", IdeaCardsBlock()),
    ("group_cards", GroupCardsBlock()),
    ("resource_carousel", ResourceCarouselBlock()),
    ("collaborator_grid", CollaboratorGridBlock()),
    ("committee_table", CommitteeTableBlock()),
    ("partner_spotlight", PartnerSpotlightBlock()),
    ("info_card", InfoCardBlock()),
    ("map_embed", MapEmbedBlock()),
    ("world_regions", WorldRegionsBlock()),
    ("mission_panel", MissionPanelBlock()),
    ("youtube_playlist", YouTubePlaylistBlock()),
    ("table_of_contents", TableOfContentsBlock()),
    ("calendar_notice", CalendarNoticeBlock()),
]

API_BLOCKS = [
    ("api_items", ApiItemsBlock()),
    ("api_gallery", ApiGalleryBlock()),
    ("api_activities", ApiActivitiesBlock()),
    ("api_global_community", ApiGlobalCommunityBlock()),
    ("api_team", ApiTeamBlock()),
    ("api_projects", ApiProjectsBlock()),
    ("api_region_directory", ApiRegionDirectoryBlock()),
    ("api_events", ApiEventsBlock()),
    ("api_event_map", ApiEventMapBlock()),
]

PAGE_BLOCKS = CMS_BLOCKS + API_BLOCKS
