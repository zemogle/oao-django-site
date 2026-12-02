from wagtail.models import Site

from content.models import NavigationMenu, SiteSettings


def site_context(request):
    """Adds the header menu and the site settings to every template."""
    site = Site.find_for_request(request)
    return {
        "site_settings": SiteSettings.for_site(site) if site else None,
        "main_navigation": NavigationMenu.objects.filter(slug="main").first(),
    }
