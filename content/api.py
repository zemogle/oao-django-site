"""Read-only client for the IAU OAO API (api.iauoutreach.org).

This module keeps the same endpoints and query parameters the Next.js site
used, so the data is identical. Responses are cached for
OAO_API_CACHE_SECONDS. If the API is unreachable, functions return empty
values (and the failure is cached briefly) so pages still render.

Also includes the YouTube playlist lookup that the legacy site ran through
its own /api/playlist route.
"""

import hashlib
import json
import logging
import math
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode

import requests
from django.conf import settings
from django.core.cache import cache

from content.utils import slugify_anchor

logger = logging.getLogger(__name__)

YOUTUBE_PLAYLIST_URL = "https://www.googleapis.com/youtube/v3/playlistItems"
FAILURE_CACHE_SECONDS = 60
_FAILED = object()

EVENT_LOCATION_LABELS = {
    "in_person": "In person",
    "online": "Online",
    "hybrid": "Hybrid",
}
EVENT_TYPE_OPTIONS = [
    ("in_person", "In person"),
    ("online", "Online"),
    ("hybrid", "Hybrid"),
]


def _fetch(url, params=None):
    query = urlencode(params or {}, doseq=True)
    key = "oao-api:" + hashlib.sha256(f"{url}?{query}".encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return None if cached is _FAILED else cached
    try:
        response = requests.get(url, params=params, timeout=settings.OAO_API_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        # Log the URL without query params: YouTube requests carry an API key.
        logger.warning("Content API request failed for %s: %s", url, exc)
        cache.set(key, _FAILED, FAILURE_CACHE_SECONDS)
        return None
    cache.set(key, payload, settings.OAO_API_CACHE_SECONDS)
    return payload


LEGACY_IMAGE_PREFIX = "/images/"
LEGACY_IMG_SRC = re.compile(r"""(src=["'])(/images/[^"']+)""")


def legacy_asset_url(path):
    """Serve a legacy /images/ path from media/legacy when we have a copy.

    Otherwise point at the live site, so the image still resolves.
    See tools/fetch_live_assets.py.
    """
    local = Path(settings.MEDIA_ROOT) / "legacy" / path.lstrip("/")
    if local.is_file():
        return f"{settings.MEDIA_URL.rstrip('/')}/legacy{quote(path)}"
    return settings.OAO_LEGACY_ASSET_BASE.rstrip("/") + quote(path)


def _rewrite_legacy_assets(value):
    """Rewrite relative legacy image paths in API data, including inside HTML."""
    if isinstance(value, str):
        if value.startswith(LEGACY_IMAGE_PREFIX):
            return legacy_asset_url(value)
        if "src=" in value and LEGACY_IMAGE_PREFIX in value:
            return LEGACY_IMG_SRC.sub(
                lambda match: match.group(1) + legacy_asset_url(match.group(2)), value
            )
        return value
    if isinstance(value, dict):
        return {key: _rewrite_legacy_assets(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rewrite_legacy_assets(item) for item in value]
    return value


def get_json(path, params=None):
    payload = _fetch(f"{settings.OAO_API_URL.rstrip('/')}{path}", params)
    if payload is None:
        return None
    return _rewrite_legacy_assets(payload)


def _data_list(payload, key="data"):
    if isinstance(payload, dict):
        payload = payload.get(key)
    return payload if isinstance(payload, list) else []


def _data_dict(payload, key="data"):
    if isinstance(payload, dict):
        payload = payload.get(key)
    return payload if isinstance(payload, dict) else {}


# --- Page content keyed by page_type -------------------------------------


def get_items(page_type):
    return _data_list(get_json("/items", {"page_type": page_type}))


def get_carrousel(page_type):
    return _data_list(get_json("/carrousels", {"page_type": page_type}))


def get_activities(page_type):
    return _data_list(get_json("/activities", {"page_type": page_type}))


def get_banner(page_type):
    if not page_type:
        return None
    data = get_json("/banners", {"page_type": page_type})
    banner = _data_dict(data)
    if not banner and isinstance(data, dict) and isinstance(data.get("data"), list):
        banner = data["data"][0] if data["data"] else {}
    return banner or None


# --- Site-wide API content -------------------------------------------------


def get_global_community():
    payload = get_json("/global_community_items")
    return _data_list(payload, key="items") if isinstance(payload, dict) else []


def get_members():
    return _data_list(get_json("/members_oao", {"isActive": "true"}))


def get_projects():
    return _data_list(get_json("/projects"))


def get_categories():
    return _data_list(get_json("/categories"))


def get_countries():
    """NOC countries, used as the 'Select your NOC' choices on the registration form."""
    return _data_list(get_json("/countries"))


def create_event(fields, image_file):
    """POST a new event to the API, as the legacy registration form did.

    `fields` is a list of (key, value) pairs using the API's ``event[...]``
    names. Returns the created event (dict) or None if the API refused it.
    """
    url = f"{settings.OAO_API_URL.rstrip('/')}/events"
    image_file.seek(0)
    files = {
        "event[event_image]": (
            image_file.name,
            image_file.read(),
            getattr(image_file, "content_type", None) or "application/octet-stream",
        )
    }
    try:
        response = requests.post(
            url, data=fields, files=files, timeout=settings.OAO_API_TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Event submission to %s failed: %s", url, exc)
        return None


def get_region(slug):
    payload = get_json(f"/regions/{slug}")
    return payload if isinstance(payload, dict) else {}


def get_country(slug):
    payload = get_json(f"/countries/{slug}")
    if isinstance(payload, dict) and payload.get("country"):
        return payload
    return None


def get_events(params):
    payload = get_json("/events", params)
    return payload if isinstance(payload, dict) else {}


# --- View models used by the block templates -------------------------------


def _card(
    title,
    html="",
    *,
    anchor="",
    card_type="secondary",
    two_columns=False,
    full_width=False,
    image_url="",
    image_alt="",
    image_caption="",
    link_href="",
    link_label="",
    link_target="_self",
):
    return {
        "anchor": anchor or slugify_anchor(title),
        "title": title,
        "html": html,
        "card_type": card_type or "secondary",
        "two_columns": bool(two_columns),
        "full_width": bool(full_width),
        "image_url": image_url or "",
        "image_alt": image_alt or "",
        "image_caption": image_caption or "",
        "link_href": link_href or "",
        "link_label": link_label or "",
        "link_target": link_target or "_self",
    }


def item_view(item):
    """Map one API item to a renderable view, keyed by its section_type.

    1 = content card, 2 = parallax banner, 3 = clickable image,
    4 = YouTube playlist, 5 = schedule with an image gallery.
    """
    section_type = item.get("section_type")
    title = item.get("title") or ""
    link_url = item.get("link_url") or ""
    link_label = item.get("link_label") or ""

    if section_type == 1:
        return {
            "kind": "card",
            "data": _card(
                title,
                item.get("text") or "",
                anchor=item.get("id_title") or "",
                card_type=item.get("type_card"),
                two_columns=item.get("two_columns"),
                full_width=item.get("wfull"),
                image_url=item.get("image_url"),
                image_alt=item.get("image_alt"),
                image_caption=item.get("image_caption"),
                link_href=link_url if link_url and link_label else "",
                link_label=link_label if link_url and link_label else "",
                link_target=item.get("link_target"),
            ),
        }
    if section_type == 2:
        return {
            "kind": "parallax",
            "data": {
                "title": title,
                "subtitle": "",
                "size": item.get("size") or "lg",
                "image_url": item.get("image_url") or "",
                "caption": item.get("image_caption") or "",
                "show_animation": False,
                "link_href": "",
                "link_label": "",
            },
        }
    if section_type == 3:
        return {
            "kind": "image_link",
            "data": {
                "href": link_url or "#",
                "target": item.get("link_target") or "_self",
                "image_url": item.get("image_url") or "",
                "mobile_image_url": item.get("img_url_min")
                or item.get("image_url")
                or "",
                "alt": item.get("image_alt") or "",
            },
        }
    if section_type == 4:
        return {
            "kind": "playlist",
            "data": {"videos": get_youtube_videos(link_url)},
        }
    if section_type == 5:
        return {
            "kind": "schedule",
            "data": {
                "title": title,
                "text": item.get("text") or "",
                "link_label": link_label,
                "link_href": link_url,
                "images": _schedule_images(item.get("image_url")),
            },
        }
    return None


def _schedule_images(raw):
    try:
        parsed = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [
        legacy_asset_url(url) if url.startswith(LEGACY_IMAGE_PREFIX) else url
        for url in parsed
        if url
    ]


def project_card(project):
    return _card(
        project.get("title") or "",
        project.get("text") or "",
        anchor=project.get("id_title") or "",
        card_type=project.get("type_card"),
        two_columns=project.get("two_columns"),
        full_width=project.get("wfull"),
        image_url=project.get("image_url"),
        image_alt=project.get("image_alt"),
        image_caption=project.get("image_caption"),
        link_href=project.get("link_url") or "",
        link_label=project.get("link_label") or "",
        link_target=project.get("link_target") or "_blank",
    )


def region_directory_rows(region_slug):
    countries = get_region(region_slug).get("countries") or []
    rows = []
    for country in countries:
        coordinators = country.get("coordinators") or []
        first = coordinators[0] if coordinators else {}
        name = country.get("name") or ""
        rows.append(
            {
                "name": name,
                "logo_url": (country.get("url_img") or "").strip(),
                "coordinator": first.get("name") or "",
                "email": first.get("email") or "",
                "website": country.get("webSite") or "",
                "detail_path": f"{country.get('slug')}/" if coordinators else "",
                "apply_href": (
                    "mailto:public@oao.iau.org?subject=Apply to be a Noc"
                    f"&body=I would like to apply to be the National Outreach "
                    f"Coordinator for {name}"
                ),
            }
        )
    return rows


def _event_view(event):
    return {
        "id": event.get("id"),
        "name": event.get("name") or "",
        "city": event.get("city") or "",
        "country": event.get("country") or "",
        "start_date": event.get("start_date") or "",
        "end_date": event.get("end_date") or "",
        "description": event.get("brief_description") or "",
        "website": event.get("website") or "",
        "image_url": event.get("event_image_url") or "",
        "location": EVENT_LOCATION_LABELS.get(event.get("location_of_event"), ""),
        "categories": [c.get("name") for c in event.get("categories") or []],
    }


def _querystring(request, **updates):
    query = request.GET.copy()
    for key, value in updates.items():
        query[key] = value
    return query.urlencode()


def events_listing(request, per_page=18):
    """Filtered, paginated events for the astronomy outreach page.

    Filters come from GET parameters (country, event_type, categories, page)
    and are passed to the API with the same parameter names the legacy
    site used.
    """
    try:
        page = max(int(request.GET.get("page", 1)), 1)
    except ValueError:
        page = 1
    country = request.GET.get("country", "")
    event_type = request.GET.get("event_type", "")
    categories = [value for value in request.GET.getlist("categories") if value]

    params = {
        "page": page,
        "limit": per_page,
        "order_by": "start_date",
        "order_dir": "desc",
        "active": "true",
    }
    if country:
        params["country"] = country
    if event_type:
        params["event_type"] = event_type
    if categories:
        params["categories[]"] = categories

    payload = get_events(params)
    total_events = payload.get("total_events") or 0
    total_pages = max(math.ceil(total_events / per_page), 1)

    page_links = [
        {
            "number": number,
            "url": "?" + _querystring(request, page=number),
            "current": number == page,
        }
        for number in range(1, total_pages + 1)
        if number in (1, total_pages) or abs(number - page) <= 2
    ]

    return {
        "events": [_event_view(event) for event in payload.get("events") or []],
        "countries": payload.get("countries") or [],
        "categories": get_categories(),
        "filters": {
            "country": country,
            "event_type": event_type,
            "categories": categories,
        },
        "event_type_options": EVENT_TYPE_OPTIONS,
        "page_number": page,
        "total_pages": total_pages,
        "page_links": page_links,
        "prev_url": f"?{_querystring(request, page=page - 1)}" if page > 1 else "",
        "next_url": f"?{_querystring(request, page=page + 1)}"
        if page < total_pages
        else "",
    }


def _member_view(member):
    return {
        "name": member.get("name") or "",
        "role": member.get("role") or "",
        "affiliation": member.get("affiliation") or "",
        "email": member.get("email") or "",
        "description": member.get("description") or "",
        "image_url": member.get("url_image") or "",
        "appointed_start": member.get("appointed_start") or "",
        "appointed_end": member.get("appointed_end") or "",
    }


def country_view(payload):
    """Shape for the country detail page (``/countries/<slug>`` response)."""
    country = payload.get("country") or {}
    social = payload.get("social_media") or {}
    events = get_events({"iau_member": country.get("id"), "limit": 6, "page": 1})
    return {
        "name": country.get("name") or "",
        "description": country.get("description") or "",
        "logo_url": (country.get("url_img") or "").strip(),
        "website": country.get("webSite") or "",
        "email": country.get("email") or "",
        "facebook": social.get("facebook") or "",
        "instagram": social.get("instagram") or "",
        "current_members": [
            _member_view(m) for m in payload.get("activer_members") or []
        ],
        "former_members": [
            _member_view(m) for m in payload.get("others_members") or []
        ],
        "events": [_event_view(e) for e in events.get("events") or []],
    }


def map_events():
    year = date.today().year
    payload = get_events(
        {
            "all": "true",
            "start_date_from": f"{year}-01-01",
            "start_date_to": f"{year}-12-31",
        }
    )
    events = []
    for event in payload.get("events") or []:
        try:
            lat = float(event.get("latitude"))
            lng = float(event.get("longitude"))
        except (TypeError, ValueError):
            continue
        events.append(
            {
                "id": event.get("id"),
                "name": event.get("name") or "",
                "country": event.get("country") or "",
                "start_date": event.get("start_date") or "",
                "lat": lat,
                "lng": lng,
            }
        )
    return events


def get_youtube_videos(playlist_id):
    if not playlist_id or not settings.YOUTUBE_API_KEY:
        return []
    payload = _fetch(
        YOUTUBE_PLAYLIST_URL,
        {
            "part": "snippet",
            "playlistId": playlist_id,
            "maxResults": 20,
            "key": settings.YOUTUBE_API_KEY,
        },
    )
    if not isinstance(payload, dict):
        return []
    videos = []
    for item in payload.get("items") or []:
        snippet = item.get("snippet") or {}
        video_id = (snippet.get("resourceId") or {}).get("videoId")
        title = snippet.get("title") or ""
        if not video_id or title == "Private video":
            continue
        thumbnail = ((snippet.get("thumbnails") or {}).get("default") or {}).get(
            "url", ""
        )
        videos.append({"id": video_id, "title": title, "thumbnail": thumbnail})
    return videos
