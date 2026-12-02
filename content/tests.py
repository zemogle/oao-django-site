from datetime import date
from unittest import mock

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from wagtail.models import Page

from content import api
from content.models import ContactEmail, SiteSettings

FAKE_ITEMS = [
    {
        "title": "Card one",
        "id_title": "card-one",
        "section_type": 1,
        "text": "<p>Card text</p>",
        "type_card": "secondary",
        "two_columns": False,
        "wfull": True,
        "image_url": "",
        "link_url": "",
        "link_label": "",
        "link_target": "_self",
    },
    {
        "title": "Parallax one",
        "section_type": 2,
        "size": "md",
        "image_url": "https://example.org/parallax.jpg",
        "image_caption": "Parallax credit",
    },
    {
        "title": "Link image",
        "section_type": 3,
        "link_url": "https://example.org/",
        "link_target": "_blank",
        "image_url": "https://example.org/desktop.jpg",
        "img_url_min": "https://example.org/mobile.jpg",
        "image_alt": "Link alt",
    },
    {
        "title": "Schedule block",
        "section_type": 5,
        "text": "Schedule text",
        "link_label": "Go to schedule",
        "link_url": "https://example.org/schedule",
        "image_url": '["https://example.org/schedule-1.jpg"]',
    },
]

FAKE_REGION = {
    "region": {"id": 1, "name": "Africa", "slug": "africa"},
    "countries": [
        {
            "name": "Kenya",
            "slug": "kenya",
            "url_img": "https://example.org/kenya.png",
            "webSite": "",
            "coordinators": [{"name": "Jane Doe", "email": "jane@example.org"}],
        },
        {
            "name": "Chad",
            "slug": "chad",
            "url_img": "",
            "webSite": "",
            "coordinators": [],
        },
    ],
}

FAKE_COUNTRY = {
    "country": {
        "id": 7,
        "name": "Kenya",
        "slug": "kenya",
        "description": "Kenya description",
        "url_img": "https://example.org/kenya.png",
        "webSite": "https://kenya.example",
        "email": "",
    },
    "activer_members": [
        {
            "name": "Jane Doe",
            "role": "NOC",
            "affiliation": "University",
            "email": "jane@example.org",
            "description": "",
            "url_image": "",
            "appointed_start": "2024",
            "appointed_end": "2027",
        }
    ],
    "others_members": [],
    "social_media": {"facebook": "https://facebook.example/kenya"},
    "region": {},
}


def fake_api(url, params=None):
    """Stands in for the OAO API. Returns the same shapes the real API returns."""
    fake_api.calls.append((url, params))
    if url.endswith("/items"):
        return {"data": FAKE_ITEMS}
    if url.endswith("/carrousels"):
        return {
            "data": [
                {
                    "id": 1,
                    "image_url": "https://example.org/gallery.jpg",
                    "caption": "Gallery caption",
                    "description": "Gallery description",
                }
            ]
        }
    if url.endswith("/activities"):
        return {
            "data": [
                {
                    "title": "Activity title",
                    "description": "<p>Activity text</p>",
                    "url_img": None,
                    "link_url": "https://example.org/act",
                    "link_label": "Activity link",
                    "link_target": "_blank",
                    "page_type": "x",
                    "type_activity": "x",
                }
            ]
        }
    if url.endswith("/banners"):
        return {
            "data": {
                "title": "API banner title",
                "subtitle": "API subtitle",
                "caption": "API caption",
                "image_url": "https://example.org/banner.jpg",
            }
        }
    if url.endswith("/global_community_items"):
        return {
            "items": [
                {
                    "src": "https://example.org/tile.jpg",
                    "url": "/about-us/",
                    "alt": "Tile alt",
                }
            ]
        }
    if url.endswith("/members_oao"):
        return {
            "data": [
                {
                    "name": "Dr Test Member",
                    "role": "Director",
                    "image": "https://example.org/member.jpg",
                    "description": "Member bio",
                }
            ]
        }
    if url.endswith("/projects"):
        return {
            "data": [
                {
                    "title": "Project A",
                    "text": "<p>Project text</p>",
                    "type_card": "secondary",
                    "two_columns": False,
                    "wfull": False,
                    "image_url": "",
                    "image_alt": "",
                    "link_url": "https://example.org/project",
                    "link_label": "More",
                    "link_target": "_blank",
                    "id_title": "project-a",
                }
            ]
        }
    if "/regions/" in url:
        return FAKE_REGION
    if "/countries/" in url:
        return FAKE_COUNTRY
    if url.endswith("/categories"):
        return [{"id": 1, "name": "Workshop"}]
    if url.endswith("/countries"):
        return [{"id": 7, "name": "Kenya"}]
    if url.endswith("/events"):
        if params and params.get("all") == "true":
            return {
                "events": [
                    {
                        "id": 9,
                        "name": "Map event",
                        "country": "Kenya",
                        "start_date": "2026-05-01",
                        "latitude": "-1.2",
                        "longitude": "36.8",
                    }
                ]
            }
        return {
            "events": [
                {
                    "id": 3,
                    "name": "Listed event",
                    "city": "Nairobi",
                    "country": "Kenya",
                    "start_date": "2026-05-01T00:00:00Z",
                    "end_date": "2026-05-02T00:00:00Z",
                    "brief_description": "Event description",
                    "website": "https://example.org/event",
                    "event_image_url": "",
                    "location_of_event": "online",
                    "categories": [{"id": 1, "name": "Workshop"}],
                }
            ],
            "countries": ["Kenya"],
            "total_events": 1,
        }
    return None


class OAOSiteTests(TestCase):
    fixtures = ["oao_content.json"]

    def setUp(self):
        cache.clear()
        self.client = Client(HTTP_HOST="localhost")
        fake_api.calls = []
        patcher = mock.patch("content.api._fetch", side_effect=fake_api)
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def test_every_live_page_renders(self):
        for page in Page.objects.live().specific().exclude(depth=1):
            with self.subTest(page=page.url):
                response = self.get(page.url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "{{")
                self.assertNotContains(response, "None")

    def test_pages_render_when_api_is_down(self):
        self.fetch.side_effect = lambda url, params=None: None
        for path in [
            "/",
            "/global-projects/dark-and-quiet-skies/",
            "/nocs-network/africa/",
            "/astronomy-outreach/",
        ]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path).status_code, 200)

    def test_home_shows_api_items_and_banner(self):
        response = self.get("/")
        self.assertContains(response, "API banner title")
        self.assertContains(response, "API subtitle")
        self.assertContains(response, "Card one")
        self.assertContains(response, "Parallax one")
        self.assertContains(response, "https://example.org/mobile.jpg")
        self.assertContains(response, "Schedule block")
        self.assertContains(response, "Tile alt")
        self.assertContains(response, "A community for the stars")

    def test_global_project_has_toc_api_gallery_and_calendar_notice(self):
        response = self.get("/global-projects/dark-and-quiet-skies/")
        self.assertContains(response, 'href="#card-one"')
        self.assertContains(response, "Gallery description")
        self.assertContains(response, "Activity title")
        self.assertContains(
            response, f"Dark and Quiet Skies Calendar {date.today().year} - Update"
        )
        self.assertContains(response, "public@oao.iau.org")

    def test_inclusive_page_shows_cms_resources(self):
        response = self.get("/global-projects/inclusive-astronomy-communication/")
        self.assertContains(response, "Stars in your hand")
        self.assertContains(response, "NASA 3D Resources")

    def test_region_directory_lists_countries_from_api(self):
        response = self.get("/nocs-network/africa/")
        self.assertContains(response, "Kenya")
        self.assertContains(response, "Jane Doe")
        self.assertContains(response, "Open position")
        self.assertContains(response, 'href="kenya/"')

    def test_country_page_is_routed_from_region_and_loaded_from_api(self):
        response = self.get("/nocs-network/africa/kenya/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "National Outreach Coordinators of Kenya")
        self.assertContains(response, "Kenya description")
        self.assertContains(response, "Jane Doe")

    def test_unknown_country_returns_404(self):
        self.fetch.side_effect = lambda url, params=None: None
        self.assertEqual(self.get("/nocs-network/africa/nowhere/").status_code, 404)

    def test_events_listing_passes_filters_to_api(self):
        response = self.get(
            "/astronomy-outreach/?country=Kenya&categories=1&event_type=online"
        )
        self.assertContains(response, "Listed event")
        events_calls = [
            params
            for url, params in fake_api.calls
            if url.endswith("/events") and params and "country" in params
        ]
        self.assertTrue(events_calls)
        params = events_calls[-1]
        self.assertEqual(params["country"], "Kenya")
        self.assertEqual(params["categories[]"], ["1"])
        self.assertEqual(params["event_type"], "online")
        self.assertEqual(params["limit"], 18)

    def test_events_listing_year_token_is_filled(self):
        response = self.get("/astronomy-outreach/")
        self.assertContains(response, f"Global Events for {date.today().year}")

    def test_events_map_lists_coordinates(self):
        response = self.get("/astronomy-outreach/map/")
        self.assertContains(response, "Map event")

    def test_about_page_shows_api_team(self):
        response = self.get("/about-us/")
        self.assertContains(response, "Dr Test Member")
        self.assertContains(response, "Steering Committee")

    def test_rules_page_shows_api_items_and_faq(self):
        response = self.get("/rules-to-name-a-star/")
        self.assertContains(response, "Card one")
        self.assertContains(response, "What is the IAU")

    def test_navigation_dropdown_labels_render(self):
        response = self.get("/")
        self.assertContains(response, "<span>World Regions</span>")
        self.assertContains(response, 'href="/nocs-network/africa/"')
        self.assertContains(response, "Register your event")

    def test_public_engagement_shows_api_projects(self):
        response = self.get("/public-engagement/")
        self.assertContains(response, "Project A")

    def test_youtube_playlist_needs_a_key(self):
        with override_settings(YOUTUBE_API_KEY=""):
            self.assertEqual(api.get_youtube_videos("PL123"), [])

    @override_settings(DEBUG=False)
    def test_404_uses_site_settings_copy(self):
        response = self.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page Not Found", status_code=404)
        self.assertContains(response, "couldn", status_code=404)

    def test_footer_and_navigation_come_from_snippets_and_settings(self):
        response = self.get("/")
        self.assertContains(response, "/about-us/")
        self.assertContains(response, "Astronomy for everyone")
        self.assertContains(response, "https://www.facebook.com/IAUoutreach")

    def test_site_settings_and_snippets_loaded(self):
        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertTrue(
            ContactEmail.objects.filter(email="public@oao.iau.org").exists()
        )


class FixtureIntegrityTests(TestCase):
    fixtures = ["oao_content.json"]

    def test_page_tree_is_consistent(self):
        home = Page.objects.get(pk=2)
        self.assertEqual(home.path, "00010001")
        self.assertEqual(home.url_path, "/home/")
        for page in Page.objects.all():
            children = Page.objects.filter(
                path__startswith=page.path, depth=page.depth + 1
            )
            self.assertEqual(page.numchild, children.count(), page.url_path)
            self.assertTrue(page.url_path.startswith("/home/") or page.depth <= 2)

    def test_navigation_links_point_at_live_pages(self):
        from content.models import NavigationMenu

        menu = NavigationMenu.objects.get(slug="main")
        links = []
        for item in menu.items:
            links.append(item.value["link"])
            for child in item.value["children"]:
                links.append(child["link"])
                links.extend(child["sub_links"])
        for link in links:
            if link["page"]:
                self.assertTrue(link["page"].live, link["page"].url_path)


VALID_EVENT = {
    "name": "Dark sky walk",
    "city": "Nairobi",
    "country": "Kenya",
    "latitude": "-1.2",
    "longitude": "36.8",
    "brief_description": "A guided walk under dark skies for families.",
    "start_date": "2026-05-01",
    "end_date": "2026-05-02",
    "website": "https://example.org/event",
    "organizer": "Nairobi Astronomy Club",
    "contact_name": "Jane Doe",
    "contact_email": "jane@example.org",
    "location_of_event": "in_person",
    "keywords": "stars, dark skies",
    "categories": ["1"],
    "participants": "40",
    "is_iau_member": "1",
    "iau_member": "7",
}


def poster(name="poster.png", size=2048, content_type="image/png"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, b"\x89PNG" + b"0" * size, content_type=content_type)


class EventRegistrationTests(TestCase):
    fixtures = ["oao_content.json"]
    url = "/astronomy-outreach/events/register/"

    def setUp(self):
        cache.clear()
        fake_api.calls = []
        self.client = Client(HTTP_HOST="localhost")
        patcher = mock.patch("content.api._fetch", side_effect=fake_api)
        patcher.start()
        self.addCleanup(patcher.stop)

    def post_event(self, **overrides):
        data = {**VALID_EVENT, "event_image": poster(), **overrides}
        return self.client.post(self.url, data)

    def test_form_is_rendered_with_api_choices(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="event_image"')
        self.assertContains(response, "Submit my event")
        self.assertContains(response, "Workshop")
        self.assertContains(response, "Kenya")

    def test_empty_submission_shows_legacy_messages(self):
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "The name of the event is required and must have at least 3 characters.",
        )
        self.assertContains(response, "The event image is required.")

    def test_valid_submission_posts_to_api_and_redirects(self):
        with mock.patch("content.api.requests.post") as post:
            post.return_value.json.return_value = {"id": 1}
            response = self.post_event()
        self.assertRedirects(
            response, self.url + "?submitted=1", fetch_redirect_response=False
        )
        kwargs = post.call_args.kwargs
        self.assertEqual(post.call_args.args[0], "https://api.iauoutreach.org/events")
        fields = kwargs["data"]
        self.assertIn(("event[name]", "Dark sky walk"), fields)
        self.assertIn(("event[iau_member]", "7"), fields)
        self.assertIn(("event[keywords][]", "stars"), fields)
        self.assertIn(("event[keywords][]", "dark skies"), fields)
        self.assertIn(("event[categories][]", "1"), fields)
        self.assertIn("event[event_image]", kwargs["files"])

    def test_success_message_after_redirect(self):
        response = self.client.get(self.url + "?submitted=1")
        self.assertContains(response, "Thank you for submitting your event.")

    def test_api_failure_keeps_the_form_and_shows_error(self):
        import requests

        with mock.patch(
            "content.api.requests.post", side_effect=requests.ConnectionError("down")
        ):
            response = self.post_event()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Error creating event, please try again.")

    def test_end_date_before_start_is_rejected(self):
        with mock.patch("content.api.requests.post") as post:
            response = self.post_event(end_date="2026-04-01")
        post.assert_not_called()
        self.assertContains(response, "End date must be after the start date.")

    def test_large_image_is_rejected(self):
        with mock.patch("content.api.requests.post") as post:
            response = self.post_event(event_image=poster(size=1024 * 1024 + 10))
        post.assert_not_called()
        self.assertContains(response, "The file is too large. Maximum allowed is 1MB.")

    def test_noc_is_required_when_member(self):
        with mock.patch("content.api.requests.post") as post:
            response = self.post_event(iau_member="")
        post.assert_not_called()
        self.assertContains(response, "Select your NOC")

    def test_non_member_sends_zero_as_noc(self):
        with mock.patch("content.api.requests.post") as post:
            post.return_value.json.return_value = {"id": 2}
            self.post_event(is_iau_member="2", iau_member="")
        self.assertIn(("event[iau_member]", "0"), post.call_args.kwargs["data"])


class LegacyAssetTests(TestCase):
    def setUp(self):
        import shutil
        import tempfile
        from pathlib import Path

        cache.clear()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media)
        local = Path(self.media) / "legacy" / "images" / "home" / "parallax-bg.jpg"
        local.parent.mkdir(parents=True)
        local.write_bytes(b"x")
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

    def test_local_copy_is_served_from_media(self):
        payload = {
            "data": {
                "title": "Banner",
                "image_url": "/images/home/parallax-bg.jpg",
                "caption": '<p><img src="/images/home/parallax-bg.jpg"></p>',
            }
        }
        with mock.patch("content.api._fetch", return_value=payload):
            banner = api.get_banner("home")
        self.assertEqual(
            banner["image_url"], "/media/legacy/images/home/parallax-bg.jpg"
        )
        self.assertIn(
            'src="/media/legacy/images/home/parallax-bg.jpg"', banner["caption"]
        )

    def test_missing_copy_points_at_live_site(self):
        payload = {
            "data": [
                {
                    "title": "Item",
                    "section_type": 3,
                    "image_url": "/images/100hours/100-27.png",
                    "link_url": "https://example.org",
                }
            ]
        }
        with mock.patch("content.api._fetch", return_value=payload):
            views = api.get_items("100-hours-of-astronomy")
        self.assertEqual(
            views,
            [
                {
                    "title": "Item",
                    "section_type": 3,
                    "image_url": "https://iauoutreach.org/images/100hours/100-27.png",
                    "link_url": "https://example.org",
                }
            ],
        )

    def test_external_urls_are_untouched(self):
        payload = {
            "data": {
                "title": "Banner",
                "image_url": "https://cdn.eso.org/images/large/eso0908a.jpg",
            }
        }
        with mock.patch("content.api._fetch", return_value=payload):
            banner = api.get_banner("pluto-qa")
        self.assertEqual(
            banner["image_url"], "https://cdn.eso.org/images/large/eso0908a.jpg"
        )


class StylesheetTests(TestCase):
    fixtures = ["oao_content.json"]

    def test_stylesheet_is_shipped_and_linked(self):
        from django.contrib.staticfiles import finders

        self.assertIsNotNone(finders.find("content/css/site.css"))
        cache.clear()
        with mock.patch("content.api._fetch", return_value=None):
            response = Client(HTTP_HOST="localhost").get("/")
        self.assertContains(response, "content/css/site.css")
        self.assertContains(response, "<title>IAU Office for Astronomy Outreach</title>")
