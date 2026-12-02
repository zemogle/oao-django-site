"""Page models. One model per distinct page family on the legacy site.

All pages share the same hero (banner) fields and the same ``body``
StreamField. The body is built from the blocks in content/blocks.py, so
editors compose each page from reusable components.

Pages that also show API data (items, banners, carousels, activities) set
``api_page_type``. That value is the page_type the OAO API expects.
"""

from django.db import models
from django.db.models import SET_NULL
from django.http import Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.images import get_image_model_string
from wagtail.models import Page
from wagtail.url_routing import RouteResult

from content import api
from content.blocks import PAGE_BLOCKS
from content.forms import EventRegistrationForm


class BasePage(Page):
    """Abstract base: hero banner, API page_type and the page body."""

    api_page_type = models.CharField(
        max_length=100,
        blank=True,
        help_text=(
            "page_type used by the OAO API (items, banners, carousels, activities). "
            "Leave blank if the page has no API content."
        ),
    )
    hero_title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Large title in the banner. Defaults to the page title.",
    )
    hero_subtitle = models.CharField(max_length=255, blank=True)
    hero_image = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=SET_NULL,
        related_name="+",
    )
    hero_image_alt = models.CharField(max_length=255, blank=True)
    hero_image_caption = models.CharField(
        max_length=500,
        blank=True,
        help_text="Photo credit, shown on hover over the info icon.",
    )
    body = StreamField(PAGE_BLOCKS, use_json_field=True, blank=True)

    content_panels = Page.content_panels + [
        FieldPanel("hero_title"),
        FieldPanel("hero_subtitle"),
        FieldPanel("hero_image"),
        FieldPanel("hero_image_alt"),
        FieldPanel("hero_image_caption"),
        FieldPanel("body"),
    ]
    settings_panels = Page.settings_panels + [FieldPanel("api_page_type")]

    class Meta:
        abstract = True

    def get_breadcrumbs(self):
        crumbs = [{"label": "Home", "href": "/"}]
        for ancestor in self.get_ancestors().filter(depth__gt=2).live():
            crumbs.append({"label": ancestor.title, "href": ancestor.url})
        crumbs.append({"label": self.hero_title or self.title, "href": ""})
        return crumbs

    def get_hero(self, banner):
        banner = banner or {}
        image = self.hero_image
        return {
            "title": banner.get("title") or self.hero_title or self.title,
            "subtitle": banner.get("subtitle") or self.hero_subtitle,
            "image_url": banner.get("image_url") or (image.file.url if image else ""),
            "image_alt": self.hero_image_alt,
            "caption": banner.get("caption") or self.hero_image_caption,
        }

    def get_template(self, request, *args, **kwargs):
        return "content/page.html"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        banner = api.get_banner(self.api_page_type)
        context["hero"] = self.get_hero(banner)
        context["breadcrumbs"] = self.get_breadcrumbs()
        return context


class HomePage(BasePage):
    """Legacy ``/`` (src/pages/index.tsx)."""

    max_count = 1


class AboutUsPage(BasePage):
    """Legacy ``/about-us``."""


class PublicEngagementPage(BasePage):
    """Legacy ``/public-engagement``."""


class ProfessionalDevelopmentPage(BasePage):
    """Legacy ``/professional-development``."""


class SectionPage(BasePage):
    """A container with no content of its own, e.g. ``/global-projects``.

    Keeps URL structure intact and lets editors add an intro in the body.
    """


class GlobalProjectPage(BasePage):
    """Global projects: 100 Hours, Women and Girls, Dark and Quiet Skies,
    Inclusive Astronomy Communication, Meet the IAU Astronomers.

    All five share one structure. The differences (which API items sit in
    which position, which blocks are present) are set in the body.
    """


class ComingSoonPage(BasePage):
    """Placeholder pages: ``/education``, ``/ask-a-question``, ``/infographics``."""

    button_label = models.CharField(max_length=60, default="Go to Home")
    button_url = models.CharField(max_length=255, default="/")

    content_panels = BasePage.content_panels + [
        FieldPanel("button_label"),
        FieldPanel("button_url"),
    ]


class NOCsNetworkPage(BasePage):
    """Legacy ``/nocs-network``."""


class NOCsRegionPage(BasePage):
    """Legacy ``/nocs-network/<region>``.

    The page's slug is the region slug used by the OAO API. Country pages
    (``/nocs-network/<region>/<country>``) are not stored in the CMS. They
    are routed here and loaded from the API, because there are about 100
    of them and the API is their source of truth.
    """

    def route(self, request, path_components):
        if (
            len(path_components) == 1
            and not self.get_children().filter(slug=path_components[0]).exists()
        ):
            return RouteResult(self, args=(path_components[0],))
        return super().route(request, path_components)

    def serve(self, request, country_slug=None, *args, **kwargs):
        if country_slug is None:
            return super().serve(request, *args, **kwargs)

        country_data = api.get_country(country_slug)
        if not country_data:
            raise Http404("Country not found")

        context = self.get_context(request)
        country = api.country_view(country_data)
        context["country"] = country
        context["hero"] = {
            "title": country["name"],
            "subtitle": "National Outreach Coordinator",
            "image_url": "",
            "image_alt": "",
            "caption": "",
        }
        crumbs = self.get_breadcrumbs()
        crumbs[-1] = {"label": self.title, "href": self.url}
        crumbs.append({"label": country["name"], "href": ""})
        context["breadcrumbs"] = crumbs
        return TemplateResponse(request, "content/nocs_country.html", context)


class AstronomyOutreachPage(BasePage):
    """Legacy ``/astronomy-outreach``: the filterable events listing."""

    events_per_page = models.PositiveSmallIntegerField(
        default=18,
        help_text="Number of events per page on the events listing.",
    )

    content_panels = BasePage.content_panels + [FieldPanel("events_per_page")]


class EventRegisterPage(BasePage):
    """Legacy ``/astronomy-outreach/events/register``.

    Hosts the registration form. Valid submissions are posted to the OAO API.
    On success the page redirects (POST/redirect/GET), so a refresh does not
    submit the event twice.
    """

    def serve(self, request, *args, **kwargs):
        categories = api.get_categories()
        countries = api.get_countries()
        form_kwargs = {"categories": categories, "countries": countries}
        submitted = request.GET.get("submitted") == "1"
        form_error = ""

        if request.method == "POST":
            form = EventRegistrationForm(request.POST, request.FILES, **form_kwargs)
            if form.is_valid():
                if api.create_event(
                    form.api_fields(), form.cleaned_data["event_image"]
                ):
                    return redirect(f"{self.url}?submitted=1")
                form_error = "Error creating event, please try again."
        else:
            form = EventRegistrationForm(**form_kwargs)

        context = self.get_context(request, *args, **kwargs)
        context.update(form=form, submitted=submitted, form_error=form_error)
        return TemplateResponse(request, "content/event_register.html", context)


class EventsMapPage(BasePage):
    """Legacy ``/astronomy-outreach/map``."""


class ContactPage(BasePage):
    """Legacy ``/contact``."""


class ApiContentPage(BasePage):
    """Pages whose content is mostly API data, plus some CMS copy.

    Used for Pluto Q&A, 3I/ATLAS and Rules to Name a Star. Set
    ``api_page_type`` to choose the data set.
    """
