"""Build the CMS content fixture from the legacy Next.js site.

Usage (from the oao-site root):

    python manage.py build_oao_fixtures --legacy ../web-site-oao/public

The legacy site keeps its page copy in TSX components, in public/locales/*.json
and its images in public/images. This command transcribes that content into
Wagtail page, snippet, settings and image records and writes one Django fixture
(content/fixtures/oao_content.json). Load it with:

    python manage.py migrate
    python manage.py loaddata content/fixtures/oao_content.json

Images are copied from the legacy folder into MEDIA_ROOT/original_images (with
flattened names) so the image records point at real files. Every record,
including the page tree (path, depth, numchild, url_path), is written
explicitly. The fixture replaces Wagtail's default welcome page (pk 2) with
the Home page.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from PIL import Image as PILImage

NAMESPACE = uuid.UUID("6f1b8f1e-0c2a-4a4e-9b6e-0a1d2c3e4f50")
TIMESTAMP = "2026-01-01T00:00:00Z"

WAGTAIL_NATIVE_FORMATS = {"JPEG": "jpg", "PNG": "png", "GIF": "gif", "WEBP": "webp"}

PAGE_CONTENT_TYPES = {
    "HomePage": "homepage",
    "AboutUsPage": "aboutuspage",
    "PublicEngagementPage": "publicengagementpage",
    "ProfessionalDevelopmentPage": "professionaldevelopmentpage",
    "SectionPage": "sectionpage",
    "GlobalProjectPage": "globalprojectpage",
    "ComingSoonPage": "comingsoonpage",
    "NOCsNetworkPage": "nocsnetworkpage",
    "NOCsRegionPage": "nocsregionpage",
    "AstronomyOutreachPage": "astronomyoutreachpage",
    "EventRegisterPage": "eventregisterpage",
    "EventsMapPage": "eventsmappage",
    "ContactPage": "contactpage",
    "ApiContentPage": "apicontentpage",
}


# ---------------------------------------------------------------------------
# Registries and warnings


class PagePath(str):
    """Placeholder for a link to a CMS page; resolved once every page exists."""


WARNINGS: list[str] = []
MISSING_IMAGES: list[str] = []
LEGACY_PUBLIC: Path = Path(".")
IMAGE_PK: dict[str, int] = {}
IMAGE_RECORDS: list[dict] = []
SNIPPET_RECORDS: list[dict] = []
SNIPPET_PK: dict[str, int] = {}
PAGES_BY_URL: dict[str, int] = {}
_counters = {"block": 0, "page": 2}


def warn(message: str) -> None:
    WARNINGS.append(message)


def image(legacy_rel: str | None) -> int | None:
    """Register a file from the legacy public/ folder, return its image pk."""
    if not legacy_rel:
        return None
    if legacy_rel in IMAGE_PK:
        return IMAGE_PK[legacy_rel]
    source = LEGACY_PUBLIC / legacy_rel
    if not source.exists():
        MISSING_IMAGES.append(legacy_rel)
        return None
    try:
        with PILImage.open(source) as opened:
            width, height = opened.size
            actual_format = opened.format
            has_alpha = opened.mode in ("RGBA", "LA", "P")
    except Exception as exc:  # e.g. AVIF without a Pillow codec
        warn(f"could not read {legacy_rel}: {exc}; using 1600x900 and the file as-is")
        width, height, actual_format, has_alpha = 1600, 900, None, False
    flat = legacy_rel.removeprefix("images/").replace("/", "__").replace(" ", "-")
    # Many legacy files have an extension that does not match their contents
    # (for example a TIFF saved as .png). Wagtail detects the format from the
    # contents, so files Wagtail cannot render are converted to JPEG or PNG
    # and named to match.
    convert_to = None
    if actual_format not in WAGTAIL_NATIVE_FORMATS:
        convert_to = "PNG" if has_alpha else "JPEG"
        warn(
            f"{legacy_rel} is {actual_format or 'unreadable'}; converted to {convert_to}"
        )
    if convert_to:
        flat = str(Path(flat).with_suffix(".png" if convert_to == "PNG" else ".jpg"))
    elif actual_format:
        flat = str(Path(flat).with_suffix("." + WAGTAIL_NATIVE_FORMATS[actual_format]))
    pk = len(IMAGE_RECORDS) + 1
    IMAGE_PK[legacy_rel] = pk
    IMAGE_RECORDS.append(
        {
            "model": "wagtailimages.image",
            "pk": pk,
            "fields": {
                "collection": 1,
                "title": Path(legacy_rel).name,
                "file": f"original_images/{flat}",
                "description": "",
                "width": width,
                "height": height,
                "created_at": TIMESTAMP,
                "uploaded_by_user": None,
                "focal_point_x": None,
                "focal_point_y": None,
                "focal_point_width": None,
                "focal_point_height": None,
                "file_size": source.stat().st_size,
                "file_hash": "",
            },
            "_source": str(source),
            "_flat": flat,
            "_convert": convert_to,
        }
    )
    return pk


def snippet(model: str, key: str, **fields) -> int:
    """Add a snippet record. `key` is a short name used by later references."""
    pk = SNIPPET_PK.get(model, 0) + 1
    SNIPPET_PK[model] = pk
    SNIPPET_RECORDS.append(
        {
            "model": f"content.{model}",
            "pk": pk,
            "fields": fields,
            "_key": f"{model}:{key}",
        }
    )
    return pk


def snippet_pk(model: str, key: str) -> int:
    for record in SNIPPET_RECORDS:
        if record["_key"] == f"{model}:{key}":
            return record["pk"]
    raise KeyError(f"unknown snippet {model}:{key}")


def next_block_id() -> str:
    _counters["block"] += 1
    return str(uuid.uuid5(NAMESPACE, f"block-{_counters['block']}"))


def block(kind: str, value=None) -> dict:
    return {"type": kind, "value": value, "id": next_block_id()}


def link(
    label: str = "", target: str | None = None, url: str = "", new_tab: bool = False
) -> dict:
    """target is a CMS path such as '/about-us'. Without it, url is used."""
    if target is not None:
        return {
            "label": label,
            "page": PagePath(target),
            "url": "",
            "open_in_new_tab": False,
        }
    return {"label": label, "page": None, "url": url, "open_in_new_tab": new_tab}


def card(
    title: str = "",
    text: str = "",
    *,
    anchor: str = "",
    card_type: str = "secondary",
    two_columns: bool = False,
    full_width: bool = False,
    image_legacy: str | None = None,
    image_alt: str = "",
    image_caption: str = "",
    link_value: dict | None = None,
) -> dict:
    return {
        "anchor_id": anchor,
        "title": title,
        "text": text,
        "card_type": card_type,
        "two_columns": two_columns,
        "full_width": full_width,
        "image": image(image_legacy),
        "image_alt": image_alt,
        "image_caption": image_caption,
        "link": link_value or link(),
    }


def parallax(
    title: str,
    image_legacy: str,
    *,
    subtitle: str = "",
    caption: str = "",
    size: str = "lg",
    animated: bool = False,
    link_value: dict | None = None,
) -> dict:
    return {
        "title": title,
        "subtitle": subtitle,
        "image": image(image_legacy),
        "caption": caption,
        "size": size,
        "show_animation": animated,
        "link": link_value or link(),
    }


def resolve(value):
    """Turn PagePath placeholders into page pks. Unknown targets become URLs."""
    if isinstance(value, dict):
        if isinstance(value.get("page"), PagePath):
            path = str(value["page"])
            url_path = "/home/" + path.strip("/") + "/" if path.strip("/") else "/home/"
            pk = PAGES_BY_URL.get(url_path)
            if pk is None:
                warn(f"link {path!r} has no matching page; stored as a URL instead")
                value = {**value, "page": None, "url": path}
            else:
                value = {**value, "page": pk, "url": ""}
        return {key: resolve(item) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve(item) for item in value]
    return value


# ---------------------------------------------------------------------------
# Page tree


class Node:
    def __init__(self, pk, model, slug, title, parent, path, depth, url_path, specific):
        self.pk = pk
        self.model = model
        self.slug = slug
        self.title = title
        self.parent = parent
        self.path = path
        self.depth = depth
        self.url_path = url_path
        self.specific = specific
        self.children: list[Node] = []
        self.seo_title = ""
        self.search_description = ""


ROOT = Node(1, "Root", "root", "Root", None, "0001", 1, "/", {})


def add_page(
    parent: Node,
    model: str,
    slug: str,
    title: str,
    *,
    pk: int | None = None,
    hero_title: str = "",
    hero_subtitle: str = "",
    hero_image: str | None = None,
    hero_image_alt: str = "",
    hero_image_caption: str = "",
    api_page_type: str = "",
    body: list | None = None,
    extra: dict | None = None,
    seo_title: str = "",
    search_description: str = "",
) -> Node:
    if pk is None:
        _counters["page"] += 1
        pk = _counters["page"]
    specific = {
        "api_page_type": api_page_type,
        "hero_title": hero_title,
        "hero_subtitle": hero_subtitle,
        "hero_image": image(hero_image),
        "hero_image_alt": hero_image_alt,
        "hero_image_caption": hero_image_caption,
        "body": body or [],
        **(extra or {}),
    }
    index = len(parent.children) + 1
    node = Node(
        pk,
        model,
        slug,
        title,
        parent,
        parent.path + f"{index:04d}",
        parent.depth + 1,
        parent.url_path + slug + "/",
        specific,
    )
    node.seo_title = seo_title
    node.search_description = search_description
    parent.children.append(node)
    PAGES_BY_URL[node.url_path] = pk
    return node


def page_records(node: Node) -> tuple[dict, dict]:
    page_record = {
        "model": "wagtailcore.page",
        "pk": node.pk,
        "fields": {
            "path": node.path,
            "depth": node.depth,
            "numchild": len(node.children),
            "translation_key": str(uuid.uuid5(NAMESPACE, f"page:{node.url_path}")),
            "locale": 1,
            "latest_revision": None,
            "live": True,
            "has_unpublished_changes": False,
            "first_published_at": TIMESTAMP,
            "last_published_at": TIMESTAMP,
            "live_revision": None,
            "go_live_at": None,
            "expire_at": None,
            "expired": False,
            "locked": False,
            "locked_at": None,
            "locked_by": None,
            "title": node.title,
            "draft_title": node.title,
            "slug": node.slug,
            "content_type": ["content", PAGE_CONTENT_TYPES[node.model]],
            "url_path": node.url_path,
            "owner": None,
            "seo_title": node.seo_title,
            "show_in_menus": False,
            "search_description": node.search_description,
            "latest_revision_created_at": None,
            "alias_of": None,
        },
    }
    specific_record = {
        "model": f"content.{node.model.lower()}",
        "pk": node.pk,
        "fields": node.specific,
    }
    return page_record, specific_record


# ---------------------------------------------------------------------------
# Snippets: contacts, collaborators, committee, FAQs, resources, notices


def build_contacts() -> None:
    snippet(
        "contactemail", "public", name="General enquiries", email="public@oao.iau.org"
    )
    snippet(
        "contactemail",
        "noc",
        name="National Outreach Coordinators",
        email="iauoutreach@oao.iau.org",
    )
    snippet(
        "contactemail", "capjournal", name="CAP Journal", email="capjournal@oao.iau.org"
    )


def build_collaborators() -> None:
    rows = [
        (
            "commission-c2",
            "IAU Commission C2",
            "We collaborate with IAU Commission C2 – Communicating Astronomy with the Public (CAP) on the CAP projects, including the CAP Conference series and CAPjournal, among other IAU-related events.",
            "about/collaborates/commissionc2-logo.png",
            "https://iau.org/CommissionC2/CommissionC2/Home.aspx",
            "bg-blue-200",
        ),
        (
            "leiden",
            "Leiden University",
            "We work closely with Leiden University's Astronomy & Society group, as well as through the IAU OAO Science Communication Internship programme.",
            "about/collaborates/universiteit-leiden-logo.png",
            "https://www.universiteitleiden.nl/",
            "bg-blue-300",
        ),
        (
            "ska",
            "SKA Organisation",
            "The SKAO provides the funding for our NOC/SKACON Funding Scheme projects - a joint funding program in which NOCs and SKACONS collaborate to perform cross-national public engagement projects",
            "about/collaborates/ska-logo.png",
            "https://www.skao.int/en",
            "bg-blue-400",
        ),
        (
            "iucaa",
            "IUCAA",
            "Astronomy communicators from IUCAA work with us on several of our programmes throughout the year.",
            "about/collaborates/iucaa-logo.jpg",
            "https://www.iucaa.in/",
            "bg-blue-500",
        ),
        (
            "ssvi",
            "Stars Shine for Everyone (SSVI)",
            "Alongside SSVI, we provide opportunities for members of our network to have access to cutting-edge telescopes.",
            "about/collaborates/SSVI.png",
            "https://www.ssvi.be/",
            "bg-blue-500",
        ),
        (
            "bresser",
            "Bresser Corporation",
            "The Bresser Corporation donates the telescopes that are distributed with the help of SSVI.",
            "about/collaborates/bresser.png",
            "https://www.bresser.com/",
            "bg-blue-500",
        ),
        (
            "astron",
            "ASTRON",
            "The OAO collaborates with ASTRON in the management of Space Scoop, a project that brings real research to beginning astronomy learners.",
            "about/collaborates/Astron.jpg",
            "https://www.astron.nl/",
            "bg-blue-500",
        ),
        (
            "eso",
            "ESO",
            "Science writing interns at the European Southern Observatory (ESO) are trained to write for non-specialist audiences through the OAO project, Space Scoop.",
            "about/collaborates/eso.tif",
            "https://www.eso.org/public/",
            "bg-blue-500",
        ),
        (
            "hku",
            "Hong Kong University",
            "Together with Hong Kong University, the OAO manages a database of dark sky brightness measurements from institutions worldwide.",
            "about/collaborates/hku.jpeg",
            "https://www.hku.hk/",
            "bg-blue-500",
        ),
    ]
    for order, (key, name, description, logo, url, colour) in enumerate(rows, start=1):
        snippet(
            "collaborator",
            key,
            name=name,
            description=description,
            logo=image(f"images/{logo}"),
            logo_alt=name,
            url=url,
            card_colour=colour,
            sort_order=order,
        )


def build_committee() -> None:
    rows = [
        ("Pedro Russo, PhD", "Steering Committee Chair, Leiden University"),
        (
            "Laura Ferrarese, PhD, FRSC",
            "IAU Assistant General Secretary, International Astronomical Union / National Research Council of Canada / University of Victoria",
        ),
        ("Masaaki Hiramatsu, PhD", "National Astronomical Observatory of Japan"),
        (
            "Kumiko Usuda-Sato, PhD",
            "Research Corporation of the University of Hawaii / National Astronomical Observatory of Japan",
        ),
    ]
    for order, (name, organisation) in enumerate(rows, start=1):
        snippet(
            "committeemember",
            name.split(",")[0].lower().replace(" ", "-"),
            name=name,
            organisation=organisation,
            sort_order=order,
        )


NOC_FAQ = [
    (
        "what-is-a-noc",
        "What is a NOC?",
        "<p>A National Outreach Coordinator (NOC) is a representative who connects astronomy communicators across their nation with the IAU Office for Astronomy Outreach to strengthen astronomy communication and education.</p>"
        "<p>By leveraging this connection, NOCs help bring astronomy-related opportunities, resources, and initiatives to their local communities, adapting them to their specific needs and contexts.</p>"
        "<p>Their role is to foster collaboration, share knowledge, and ensure that astronomy benefits society at all levels.</p>"
        "<p>The NOCs implement the IAU public engagement initiatives at the national level, disseminate information, and bridge the IAU with local/national communities. This is a totally volunteer (non-renumerated), online and international network.</p>",
    ),
    (
        "noc-must",
        "A National Outreach Coordinator must:",
        "<ul><li>Be involved with and have connections to their community.</li>"
        "<li>Be actively engaged in astronomy communication and public engagement.</li>"
        "<li>Have plans and the means to create and disseminate materials.</li>"
        "<li>Be willing to collaborate with other NOCs.</li>"
        "<li>Understand the NOC role, be willing to participate fully in the network and all it entails, and have a plan for how they will leverage the NOC role for the benefit of their communities.</li>"
        "<li>Be committed to the OAO motto: <strong>Astronomy for Everyone.</strong></li></ul>",
    ),
    (
        "noc-responsibilities",
        "What are the NOCs' responsibilities?",
        "<ul><li><b>Participate</b> in the Global Project and Themes by distributing OAO materials, engaging with the projects laid out by the OAO or independently developing projects based on the OAO's content.</li>"
        "<li><b>Attend</b> at least 50% of all NOC-related meetings held by the OAO.</li>"
        "<li><b>Share</b> activities at least once throughout the year.</li>"
        "<li><b>Report</b> on quarterly events and activities.</li>"
        "<li><b>Contribute</b> internal structures that benefit the broader network.</li>"
        "<li><b>Engage</b> with other NOCs.</li>"
        "<li><b>Act as</b> a point of contact between the IAU and OAO, and the communities the NOC represents.</li>"
        "<li><b>Develop</b> plans for the public engagement actions associated with the IAU nationwide.</li></ul>",
    ),
    (
        "join-noc-network",
        "How can I join the NOC network?",
        "<p>NOC cycles are aligned with the three-year of the IAU General Assemblies. After applying, sitting for an interview with a member of the OAO Team, and being approved by the OAO and the IAU National Member or National Committee for Astronomy (where applicable), new NOCs are brought into the network for a three-year period.</p>"
        "<p><b>What are the next steps?</b></p>"
        "<ul><li>Get in touch with your local NOC. You can find all contact information in each country's NOC site.</li>"
        "<li>If your nation is not represented by a NOC, write to us at public@oao.iau.org, to receive a link for the application form.</li>"
        "<li>After a detailed review, we will schedule an interview to discuss your work with the Office for Astronomy Outreach team.</li></ul>",
    ),
    (
        "noc-benefits",
        "What are the benefits of being part of the National Outreach Coordinators Network?",
        "<p>By becoming a member of the NOC Network, you will gain access to a range of unique benefits that will allow you to play a key role in the scientific development of your region and country, while connecting your community to the world of science. Here are some of the benefits you will enjoy:</p>"
        "<ol><li><b>Impact on your community and nation:</b> You will be actively involved in scientific projects that contribute to the progress of your environment, helping to develop and apply knowledge for the direct benefit of society.</li>"
        "<li><b>International network of science communicators:</b> You will become part of a global network spanning over 120 nations, working together to promote astronomy and science in general, creating opportunities for collaboration and mutual learning.</li>"
        "<li><b>Access to exclusive resources:</b> As an Affiliate Member of the IAU (International Astronomical Union), you will gain access to valuable academic and educational resources that will enhance your scientific knowledge and capabilities.</li>"
        "<li><b>Opportunities for funding:</b> The NOC Network will provide you with access to funding opportunities for your public engagement projects, enabling you to implement initiatives that benefit your country and promote astronomy in your region.</li></ol>"
        "<p>By joining the NOC Network, you will not only contribute to the advancement of science but also become a leader within the global astronomical community, connecting and collaborating with people from all over the world.</p>",
    ),
]

RULES_FAQ = [
    (
        "what-is-the-iau",
        "What is the IAU, and why does it name astronomical objects?",
        "<p>The International Astronomical Union (IAU) was founded in 1919 to promote and safeguard astronomy through international cooperation. It has over 13,000 individual members from 111 countries, primarily professional astronomers at the PhD level or higher. The IAU also has 87 National Members representing national science academies and astronomical organizations.</p>"
        "<p>Since its inception, the IAU has standardized celestial nomenclature to ensure clarity among astronomers worldwide. Various IAU working groups establish official names for constellations, planetary surface features, small bodies, exoplanets, and deep-space objects. Importantly, this work is scientific, not commercial.</p>"
        "<p>IAU-approved names are internationally recognized and used by scientists, space agencies, and authors of astronomical literature.</p>",
    ),
    (
        "why-numbers-and-letters",
        "Why do stars have numbers and letters instead of proper names?",
        "<p>Most stars are assigned scientific designations (alphanumeric codes) to facilitate locating, describing, and studying them. These designations are often based on catalog numbers or sky coordinates, which is crucial for databases containing millions of stars.</p>"
        "<p>Some stars do have proper names due to cultural or scientific significance (e.g., historical use in navigation, mythology, or timekeeping).</p>"
        "<p>The IAU has officially recognized a few hundred proper star names through the Working Group on Star Names (WGSN). This group is also cataloging star names from diverse cultures, with the potential to approve new official names in the future.</p>",
    ),
    (
        "does-iau-own-stars",
        "Does the IAU own the stars or celestial objects?",
        "<p>No. The IAU does not claim ownership of celestial objects. Additionally, international space treaties <strong>prevent individuals or organizations from claiming ownership of extraterrestrial land or objects.</strong></p>",
    ),
    (
        "better-ways-to-honour",
        "What are better ways to honour a loved one who loves the stars?",
        "<p>Instead of purchasing a star name, you can:</p>"
        "<ul><li>Visit a planetarium, observatory, or astronomy club for real stargazing experiences.</li>"
        "<li>Go camping in a dark sky area to appreciate the stars naturally.</li>"
        "<li>Give astronomy books, field guides, or educational materials as gifts.</li>"
        "<li>Explore online sky maps and planetarium software like <a href='https://worldwidetelescope.org/'>WorldWideTelescope</a> or <a href='https://stellarium.org/'>Stellarium.</a></li>"
        "<li>Make a donation in their name to support real astronomical research and education.</li></ul>",
    ),
]

RESOURCES = [
    (
        "stars-in-your-hand",
        "research",
        "Stars in your hand",
        "An illustrated guide to exploring the Universe in three dimensions. Astronomers have made remarkable discoveries about our Universe, despite their reliance on the flat projection, or 2D view, the sky has offered them",
        "https://mitpress.mit.edu/9780262544153/stars-in-your-hand/",
        "inclusive/stars-in-your-hand-ebook.avif",
        "Book",
        "Not free",
    ),
    (
        "equity-exclusion-book",
        "research",
        "Equity & inclusion in everyday science learning",
        "Equity, Exclusion and Everyday Science Learning explores how some people are excluded from science education and communication",
        "https://www.routledge.com/Equity-Exclusion-and-Everyday-Science-Learning-The-Experiences-of-Minoritised/Dawson/p/book/9781138289949",
        "inclusive/equity-exclusion-book.jpg",
        "Book",
        "Not free",
    ),
    (
        "equity-exclusion-zine",
        "research",
        "Zine version of the Emily Dawson book",
        "A fanzine by Sophie Wang summarizing Emily Dawson's book, 'Equity, Exclusion and Everyday Science Learning'. The book explores how some people are excluded from science education and communication.",
        "https://equityandeverydayscience.wordpress.com/zine/",
        "inclusive/equity-exclusion-zine.jpeg",
        "Zine",
        "Free",
    ),
    (
        "idata",
        "events",
        "IDATA",
        "IDATA, officially known as Research Supporting Multisensory Engagement by Blind, Visually Impaired, and Sighted Students to Advance Integrated Learning of Astronomy and Computer Science.",
        "https://idataproject.org/",
        "inclusive/Afterglow.jpeg",
        "Software tool",
        "Free",
    ),
    (
        "tactile-universe",
        "events",
        "Tactile Universe",
        "Tactile Universe is a public engagement project to open up astronomy and astrophysics to people with vision impairments",
        "https://tactileuniverse.org/",
        "inclusive/tactile-universe.jpeg",
        "Project website",
        "Free",
    ),
    (
        "ssvi",
        "events",
        "SSVI/Stars Shine For Everyone",
        "Sterren Schitteren Voor Iedereen (Stars Shine For Everyone). An Astronomy Project for children with disabilities and underserved communities around the world",
        "https://www.ssvi.be",
        "inclusive/ssvi-stars-shine-for-everyone.jpg",
        "Project website",
        "Free",
    ),
    (
        "dara",
        "events",
        "DARA",
        "This project aims to develop high tech skills using radio astronomy in a number of African countries. Radio astronomy encompasses all of the science, technology, engineering and mathematics (STEM) skills that underpin the emergence of a strong developed economy.",
        "https://www.dara-project.org/",
        "inclusive/dara-project.jpeg",
        "Project website",
        "Free",
    ),
    (
        "nasa-3d",
        "education",
        "NASA 3D Resources",
        "The 3D Resources hub stores 3D models related to NASA's various missions.",
        "https://science.nasa.gov/3d-resources/",
        "inclusive/3d-portal-nasa.png",
        "Resource website",
        "Free",
    ),
]

RESOURCE_GROUPS = [
    (
        "research",
        ["stars-in-your-hand", "equity-exclusion-book", "equity-exclusion-zine"],
    ),
    ("events", ["idata", "tactile-universe", "ssvi", "dara"]),
    ("education", ["nasa-3d"]),
]

CALENDAR_BODY = (
    "<p>All events must respect the general guidelines of the IAU Global Project and Themes, which promote the key role of astronomy for the betterment of science and society through collaboration and with a spirit of respect, tolerance, and peace.</p>"
    "<p>If you need to change your events already on the calendar, please email the IAU Office for Astronomy Outreach Team via <a href='mailto:{email}'>{email}</a> with the subject line <strong>“{subject}”</strong>.</p>"
    "<p>If you cannot submit through this form, please email the IAU Office for Astronomy Outreach team via <a href='mailto:{email}'>{email}</a> with the subject line <strong>“{subject}”</strong>.</p>"
)


def build_snippets() -> None:
    build_contacts()
    build_collaborators()
    build_committee()
    for order, (key, question, answer) in enumerate(NOC_FAQ, start=1):
        snippet(
            "faqentry", f"noc-{key}", question=question, answer=answer, sort_order=order
        )
    for order, (key, question, answer) in enumerate(RULES_FAQ, start=1):
        snippet(
            "faqentry",
            f"rules-{key}",
            question=question,
            answer=answer,
            sort_order=order,
        )
    for (
        key,
        _group,
        title,
        description,
        link_url,
        img,
        resource_type,
        access,
    ) in RESOURCES:
        snippet(
            "resource",
            key,
            title=title,
            description=description,
            link=link_url,
            image=image(f"images/{img}"),
            resource_type=resource_type,
            access=access,
        )
    snippet(
        "calendarupdatenotice",
        "default",
        name="Default calendar update",
        title="More Information",
        body=CALENDAR_BODY,
        subject_pattern="{project} Calendar {year} - Update",
        contact_email=snippet_pk("contactemail", "public"),
    )


def resource_block(group_key: str) -> dict:
    keys = dict(RESOURCE_GROUPS)[group_key]
    return block(
        "resource_carousel",
        {"category": group_key, "resources": [snippet_pk("resource", k) for k in keys]},
    )


def faq_refs(prefix: str, keys: list[str]) -> list[int]:
    return [snippet_pk("faqentry", f"{prefix}-{k}") for k in keys]


# ---------------------------------------------------------------------------
# Site settings and main navigation


def build_site_settings() -> dict:
    email = snippet_pk("contactemail", "public")
    settings_record = {
        "model": "content.sitesettings",
        "pk": 1,
        "fields": {
            "site": 1,
            "logo": image("images/logos/OAO_logo_rgb.png"),
            "footer_logo": image("images/logos/oao-logo-white.png"),
            "footer_about_heading": "Astronomy for everyone",
            "footer_about_text": "The IAU Office for Astronomy Outreach (OAO) is a joint project of the International Astronomical Union (IAU) and the National Astronomical Observatory of Japan (NAOJ), under the auspices of the National Institutes of Natural Sciences (NINS) of Japan.",
            "footer_address": "National Astronomical Observatory of Japan, 2 Chome-21-1 Osawa, Mitaka, Tokyo 181-8588, Japan",
            "footer_email": email,
            "footer_partner_logos": [
                block(
                    "logo",
                    {
                        "image": image("images/logos/iau_logo.png"),
                        "alt_text": "IAU Logo",
                        "link": link(
                            "International Astronomical Union",
                            url="https://www.iau.org",
                            new_tab=True,
                        ),
                    },
                ),
                block(
                    "logo",
                    {
                        "image": image("images/logos/logo_naoj_b_w.png"),
                        "alt_text": "National Astronomical Observatory of Japan Logo",
                        "link": link(
                            "National Astronomical Observatory of Japan",
                            url="https://www.nao.ac.jp/en/",
                            new_tab=True,
                        ),
                    },
                ),
            ],
            "footer_link_groups": [
                block(
                    "group",
                    {
                        "title": "IAU Offices and Centers",
                        "links": [
                            link(
                                "Office for Astronomy for Development",
                                url="https://astro4dev.org/",
                                new_tab=True,
                            ),
                            link(
                                "Office for Astronomy for Education",
                                url="https://astro4edu.org/",
                                new_tab=True,
                            ),
                            link(
                                "Office for Young Astronomers",
                                url="https://iau.org/OYA/About-ISYAs",
                                new_tab=True,
                            ),
                            link(
                                "Minor Planet Center (MPC)",
                                url="https://www.minorplanetcenter.net/",
                                new_tab=True,
                            ),
                            link(
                                "Centre for the Protection of the Dark and Quiet Sky from Satellite Constellation Interference",
                                url="https://cps.iau.org/",
                                new_tab=True,
                            ),
                        ],
                    },
                ),
                block(
                    "group",
                    {
                        "title": "Global Projects and Themes",
                        "links": [
                            link(
                                "100 Hours of Astronomy",
                                target="/global-projects/100-hours-of-astronomy",
                            ),
                            link(
                                "Women and Girls in Astronomy",
                                target="/global-projects/women-and-girls-in-astronomy",
                            ),
                            link(
                                "Dark and Quiet Skies",
                                target="/global-projects/dark-and-quiet-skies",
                            ),
                            link(
                                "Inclusive Astronomy Communication",
                                target="/global-projects/inclusive-astronomy-communication",
                            ),
                        ],
                    },
                ),
                block(
                    "group",
                    {
                        "title": "Quick Links",
                        "links": [
                            link("Education", target="/education"),
                            link(
                                "Rules to name a star", target="/rules-to-name-a-star"
                            ),
                            link("Ask a question", target="/ask-a-question"),
                            link("Pluto Q&A", target="/pluto-qa"),
                        ],
                    },
                ),
                block(
                    "group",
                    {
                        "title": "Resources",
                        "links": [
                            link("Infographics", target="/infographics"),
                            link("Workshops", target="/workshops"),
                        ],
                    },
                ),
            ],
            "social_links": [
                block(
                    "social",
                    {
                        "network": "facebook",
                        "url": "https://www.facebook.com/IAUoutreach",
                    },
                ),
                block(
                    "social",
                    {
                        "network": "instagram",
                        "url": "https://www.instagram.com/oao_iau/",
                    },
                ),
                block(
                    "social",
                    {
                        "network": "linkedin",
                        "url": "https://www.linkedin.com/company/iau-oao/",
                    },
                ),
                block(
                    "social",
                    {
                        "network": "youtube",
                        "url": "https://www.youtube.com/@IAUoutreach",
                    },
                ),
            ],
            "copyright_text": "Office for Astronomy Outreach. All Rights Reserved.",
            "not_found_heading": "404",
            "not_found_title": "Page Not Found",
            "not_found_message": "We're sorry, we couldn't find the page you're looking for.",
            "not_found_note": "But we're sure that what you're looking for is here somewhere.",
            "not_found_fun_fact": 'Did you know? This is a reference to a photograph showing Earth from about 6 billion kilometers away as a "Pale Blue Dot" captured by Voyager 1.',
        },
    }
    return settings_record


def build_navigation() -> dict:
    def child(label, target):
        return {"label": label, "link": link(label, target=target), "sub_links": []}

    items = [
        {
            "label": "About us",
            "link": link("About us", target="/about-us"),
            "children": [],
        },
        {
            "label": "Public Engagement",
            "link": link("Public Engagement", target="/public-engagement"),
            "children": [],
        },
        {
            "label": "Professional Development",
            "link": link(
                "Professional Development", target="/professional-development"
            ),
            "children": [],
        },
        {
            "label": "Community",
            "link": link(),
            "children": [
                child("NOCs Network", target="/nocs-network"),
                {
                    "label": "World Regions",
                    "link": link(),
                    "sub_links": [
                        link("Africa", target="/nocs-network/africa"),
                        link("Americas", target="/nocs-network/americas"),
                        link("Asia", target="/nocs-network/asia"),
                        link("Europe", target="/nocs-network/europe"),
                        link("Oceania", target="/nocs-network/oceania"),
                    ],
                },
                child("Astronomy Engagement Events", target="/astronomy-outreach"),
                {
                    "label": "Astronomy Engagement Events",
                    "link": link(),
                    "sub_links": [
                        link(
                            "Register your event",
                            target="/astronomy-outreach/events/register",
                        ),
                        link("Astronomy Events Map", target="/astronomy-outreach/map"),
                    ],
                },
            ],
        },
        {
            "label": "Contact",
            "link": link("Contact", target="/contact"),
            "children": [],
        },
    ]
    return {
        "model": "content.navigationmenu",
        "pk": 1,
        "fields": {
            "name": "Main navigation",
            "slug": "main",
            "items": [block("item", item) for item in items],
        },
    }


# ---------------------------------------------------------------------------
# Pages


HOME_DESCRIPTION = "The International Astronomical Union's Office for Astronomy Outreach (OAO) connects the science and discoveries of astronomy with people worldwide. Through global outreach programs and its National Outreach Coordinator network, the OAO fosters a vibrant community passionate about the universe. At the same time, it supports the professional development of astronomers, helping them enhance their science communication skills and bring astronomy closer to society. Together, these efforts aim to inspire curiosity and make astronomy a shared cultural experience."

OUTREACH_WELCOME = "The IAU Global Outreach Events are international outreach activities supported by the IAU Office for Astronomy Outreach, with the intent of promoting and disseminating best practices internationally. These events are developed and implemented by independent organisers internationally and we encourage outreach professionals, educators, amateur and professional astronomers, to share their stories and join our inspiring community of astronomy communicators."
OUTREACH_SUBMIT = (
    "<p>Anyone can submit an event related to astronomy that aligns with the IAU Global Outreach initiatives: promoting astronomy for the betterment of science and society, through collaboration and with a spirit of respect, tolerance and peace.</p>"
    "<p>You can register your events in the official IAU Calendar of Outreach Global Events for {year}</p>"
)
ASTRONOMY_OUTREACH_CAPTION = "Image composition showing all the ESO observatories and the Headquarters. Credit: ESO/M. Kornmesse"
ALMA_CAPTION = "This lovely equirectangular panorama captures the ALMA telescope as dusk begins to fall, turning the sky a into a bright palette of colour. ALMA may not look like a single telescope, but this battalion of high-precision antennas work together to observe the coolest components of the universe.  Credit: P. Horálek/ESO"
COMING_SOON_SUBTITLE = (
    "We're working hard to bring you something special. Check back soon to discover it."
)


def events_submit_card(anchor_title="Who can submit an event?"):
    return card(
        anchor_title,
        OUTREACH_SUBMIT,
        card_type="transparent",
        image_legacy="images/astronomy-outreach-map/astronomy_event.jpg",
        link_value=link(
            "Register your event", target="/astronomy-outreach/events/register"
        ),
    )


def events_banner_link(target):
    return block(
        "image_link",
        {
            "desktop_image": image("images/astronomy-outreach-map/EventsBanner.png"),
            "mobile_image": image(
                "images/astronomy-outreach-map/EventsBannerMobil.png"
            ),
            "alt_text": "Astronomy Engagement Events",
            "link": link("", target=target),
        },
    )


def map_banner_link():
    return block(
        "image_link",
        {
            "desktop_image": image("images/astronomy-outreach-map/MAPBanner.png"),
            "mobile_image": image("images/astronomy-outreach-map/MapBannerMobil.png"),
            "alt_text": "Astronomy Events Map",
            "link": link("", target="/astronomy-outreach/map"),
        },
    )


def build_home(root: Node) -> None:
    body = [
        block("api_items", {"start": 0, "end": 3}),
        block(
            "api_global_community",
            {
                "heading": "Global community of astronomy communicators",
                "text": "Discover our most relevant projects in astronomy and science communication. Stay up to date with our initiatives and contributions to the understanding of the Universe.",
            },
        ),
        block("api_items", {"start": 3, "end": None}),
        block(
            "background_image",
            {
                "title": "A community for the stars",
                "text": "At the OAO and the IAU, we deeply value the thoughts, questions, and ideas shared by the public. We believe that listening to you is essential for building a stronger connection between society and astronomy. This space is designed for you to easily express your doubts, share your curiosity, and get in touch with an astronomy expert who can guide you. Your voice matters, and we're here to listen.",
                "image": image("images/home/background.jpg"),
                "caption": "La Silla is located on the outskirts of the Chilean Atacama Desert, 600 km north of Santiago de Chile and at an altitude of 2400 metres. Set so far from light pollution the site has one of the darkest night skies on Earth. Credit: Diana Juncher/ESO",
            },
        ),
        block(
            "shortcut_cards",
            {
                "items": [
                    {
                        "title": "Education",
                        "description": "Find all the information you need to become a star in astronomy!",
                        "background": "bg-blue-200",
                        "link": link("", target="/education"),
                    },
                    {
                        "title": "Rules to Name a Star",
                        "description": "Check out the IAU's Official Rules to name a star.",
                        "background": "bg-blue-300",
                        "link": link("", target="/rules-to-name-a-star"),
                    },
                    {
                        "title": "Ask a Question",
                        "description": "Send us your thoughts and questions!",
                        "background": "bg-blue-400",
                        "link": link("", target="/ask-a-question"),
                    },
                    {
                        "title": "Pluto Q&A",
                        "description": "Ask and learn everything about our dear Pluto.",
                        "background": "bg-blue-500",
                        "link": link("", target="/pluto-qa"),
                    },
                ]
            },
        ),
        block(
            "parallax",
            parallax(
                "Visit Our World",
                "images/home/parallax-bg-01.jpg",
                subtitle="Astronomy Engagement Events",
                animated=True,
                link_value=link("Go to Events", target="/astronomy-outreach"),
            ),
        ),
    ]
    add_page(
        root,
        "HomePage",
        "home",
        "IAU Office for Astronomy Outreach",
        pk=2,
        api_page_type="home",
        hero_image="images/home/HomeBanner.png",
        seo_title="IAU Office for Astronomy Outreach",
        search_description=HOME_DESCRIPTION,
        body=body,
    )


def build_about(home: Node) -> None:
    body = [
        block(
            "content_card",
            card(
                "About Us",
                "<p>The International Astronomical Union's Office for Astronomy Outreach (OAO) was established in 2012 as a legacy of the International Year of Astronomy in 2009. This international year highlighted the profound impact that astronomy can have when shared with society, inspiring the creation of a dedicated office – the OAO – to strengthen the connection between the academic and scientific community and the public.</p><br><p>The OAO works to break down barriers between professional astronomers and society, fostering inclusive engagement and encouraging dialogue about the Universe and humanity's place within it. By opening the doors of the scientific community, we aim to make astronomy accessible to everyone, inspiring curiosity, discovery, and a sense of shared wonder.</p>",
                card_type="secondary",
                full_width=True,
            ),
        ),
        block(
            "content_card",
            card(
                "Astronomy for everyone",
                "Leveraging astronomy's capacity to inspire awe, the OAO is dedicated to empowering learners of all ages to engage with science through astronomy, building up global science capital through localising resources and opportunities, fostering trusting community relationships, and building an international coalition of astronomy communicators. Through its National Outreach Coordinator network that spans more than 120 nations, and with the support of the IAU membership, the OAO connects diverse communities, bridging professional and amateur astronomers, citizen scientists, communicators, and the public.",
                card_type="transparent",
                image_legacy="images/about/qatar.png",
                image_alt="A group of people gathered in the desert around a telescope, pointing at the sky.",
                image_caption="Copyright: Hani Dalee, National Outreach Coordinator Qatar.",
            ),
        ),
        block(
            "mission_panel",
            {
                "items": [
                    {
                        "title": "IAU Goal 4",
                        "text": "The OAO was created in alignment with the IAU Strategic Plan 2020-2030, and specifically with Goal 4, which states that “the IAU engages the public in astronomy through access to astronomical information and communication of the science of astronomy.”",
                    },
                    {
                        "title": "Mission",
                        "text": "The mission of the OAO is to inspire public engagement in astronomy by ensuring access to astronomical information and effectively communicating the science of the cosmos.",
                    },
                    {
                        "title": "Vision",
                        "text": "By advocating for the professionalisation of astronomy communication, the OAO is forging a sustainable path toward a future where science is accessible, trusted, and embraced by all. In doing so, we find ways to build stronger communities and collaborations, inspiring curiosity and compassion in our neighbours worldwide.",
                    },
                ]
            },
        ),
        block(
            "api_team",
            {
                "heading": "Our Team",
                "anchor_id": "our-team",
                "text": "Meet our team: a group of professionals passionate about astronomy and science communication.",
            },
        ),
        block(
            "committee_table",
            {
                "heading": "Steering Committee",
                "anchor_id": "steering-committee",
                "members": [
                    snippet_pk("committeemember", "pedro-russo"),
                    snippet_pk("committeemember", "laura-ferrarese"),
                    snippet_pk("committeemember", "masaaki-hiramatsu"),
                    snippet_pk("committeemember", "kumiko-usuda-sato"),
                ],
            },
        ),
        block(
            "section_heading",
            {
                "heading": "Partners",
                "anchor_id": "partners",
                "text": "<p>The International Astronomical Union (IAU) Office for Astronomy Outreach (OAO) is a joint venture of the International Astronomical Union IAU and the National Astronomical Observatory of Japan (NAOJ). Located in Mitaka, Tokyo, the OAO is a hub for coordinating astronomy public engagement activities worldwide.</p>",
            },
        ),
        block(
            "partner_spotlight",
            {
                "title": "International Astronomical Union (IAU)",
                "text": "The International Astronomical Union (IAU) is the world's leading organisation for professional astronomers. Founded in 1919, it brings together over 13,000 members from around the globe to promote and safeguard the science of astronomy. The Office for Astronomy Outreach (OAO) is one of the IAU's key initiatives, working to connect astronomy with society through education, communication, and engagement.",
                "logo": image("images/about/partners/iau-logo-white.png"),
                "logo_alt": "IAU Logo",
                "logo_link": "https://www.iau.org/",
                "logo_link_label": "Visit the International Astronomical Union website",
                "photo": image("images/about/partners/Banner-IAU.png"),
                "photo_alt": "A radio dish on NAOJ campus with cherry blossoms in the fore and background",
                "card_side": "left",
                "card_theme": "light",
            },
        ),
        block(
            "partner_spotlight",
            {
                "title": "National Astronomical Observatory of Japan (NAOJ)",
                "text": "The Office for Astronomy Outreach (OAO) is based in Japan, thanks to the generous support of our host institution, the National Astronomical Observatory of Japan (NAOJ). NAOJ is one of the leading research institutes in astronomy, operating world-class observatories and promoting cutting-edge astronomical research. It also plays a key role in science communication and public engagement in Japan and internationally.",
                "logo": image("images/about/partners/naoj-logo-white.png"),
                "logo_alt": "National Astronomical Observatory of Japan logo",
                "logo_link": "https://www.nao.ac.jp/en/",
                "logo_link_label": "Visit the National Astronomical Observatory of Japan website",
                "photo": image("images/professional-development/naoj.jpg"),
                "photo_alt": "A radio dish on NAOJ campus with cherry blossoms in the fore and background",
                "card_side": "right",
                "card_theme": "dark",
            },
        ),
        block(
            "collaborator_grid",
            {
                "heading": "Collaborations",
                "text": "The IAU OAO collaborates with many organisations to bring astronomy to the global public and further work toward professionalising astronomy communication",
                "collaborators": [
                    snippet_pk("collaborator", key)
                    for key in [
                        "commission-c2",
                        "leiden",
                        "ska",
                        "iucaa",
                        "ssvi",
                        "bresser",
                        "astron",
                        "eso",
                        "hku",
                    ]
                ],
            },
        ),
        block(
            "parallax",
            parallax(
                "Visit Our World",
                "images/about/background-secondary.jpg",
                subtitle="Astronomy Engagement Events",
                caption="The Swedish-ESO Submillimetre Telescope (SEST) and the Milky Way, apparently almost touching each other. Credit: ESO/A. Ghizzi Panizza",
                link_value=link("Events", target="/astronomy-outreach"),
            ),
        ),
    ]
    add_page(
        home,
        "AboutUsPage",
        "about-us",
        "About Us",
        hero_title="What is the Office for Astronomy Outreach?",
        hero_image="images/about/background-principal.jpg",
        hero_image_caption="Atacama Desert in Chile the Atacama Large Millimeter/submillimeter Array (ALMA) Credit: IAU/ESO/B. Tafreshi",
        body=body,
        seo_title="About Us",
    )


def build_public_engagement(home: Node) -> None:
    body = [
        block(
            "content_card",
            card(
                "Bridge Between the Public and Science",
                "The Office for Astronomy Outreach is dedicated to bringing astronomy closer to everyone, building bridges between the public and the discoveries of the cosmos. Through interactive projects and global collaborations, we aim to inspire new generations and strengthen the understanding of the universe from an accessible and exciting perspective.",
                card_type="secondary",
                full_width=True,
            ),
        ),
        block(
            "image_card_grid",
            {
                "heading": "Global Projects and Themes",
                "description": "Each year, the OAO hosts a Global Project, 100 Hours of Astronomy, and encourages the world to celebrate astronomy under our three themes: Women and Girls in Astronomy, Dark and Quiet Skies and Inclusive Astronomy Communication. Through our network of National Outreach Communicators, we reach countless communities worldwide.",
                "items": [
                    {
                        "title": "100 Hours of Astronomy",
                        "image": image("images/global-community/100hours.png"),
                        "alt_text": "100 Hours of Astronomy",
                        "link": link(
                            "", target="/global-projects/100-hours-of-astronomy"
                        ),
                        "hide_title": True,
                    },
                    {
                        "title": "Dark and Quiet Skies",
                        "image": image(
                            "images/global-community/dark-and-quiet-skies.png"
                        ),
                        "alt_text": "Dark and Quiet Skies",
                        "link": link(
                            "", target="/global-projects/dark-and-quiet-skies"
                        ),
                        "hide_title": True,
                    },
                    {
                        "title": "Inclusive Astronomy Communication",
                        "image": image("images/global-community/InclusiveComm.png"),
                        "alt_text": "Inclusive Astronomy Communication",
                        "link": link(
                            "",
                            target="/global-projects/inclusive-astronomy-communication",
                        ),
                        "hide_title": True,
                    },
                    {
                        "title": "Girls in Astronomy",
                        "image": image("images/global-community/WomenAndGirls.png"),
                        "alt_text": "Women and Girls in Astronomy",
                        "link": link(
                            "", target="/global-projects/women-and-girls-in-astronomy"
                        ),
                        "hide_title": True,
                    },
                ],
            },
        ),
        block(
            "feature_callout",
            {
                "heading": "Meet the Astronomers! Programme",
                "text": "Meet the IAU Astronomers! is a bridge between the public and IAU astronomers. Through this programme, the OAO aims to make the science of the IAU accessible to a wider public.",
                "image": image("images/outreach/meet-the-astronomers.png"),
                "image_alt": "",
                "link": link(
                    "More information",
                    target="/global-projects/meet-the-iau-astronomers",
                ),
                "animated": True,
                "theme": "dark",
            },
        ),
        block("api_projects", None),
        block(
            "image_card_grid",
            {
                "heading": "",
                "description": "",
                "items": [
                    {
                        "title": "Help us translate",
                        "image": image("images/she-is-as-astronomer.jpg"),
                        "alt_text": "",
                        "link": link(),
                        "hide_title": False,
                    },
                    {
                        "title": "Find translated materials",
                        "image": image("images/outreach/material.jpg"),
                        "alt_text": "",
                        "link": link(),
                        "hide_title": False,
                    },
                ],
            },
        ),
        block(
            "parallax",
            parallax(
                "Visit Our World",
                "images/outreach/background-secondary.png",
                subtitle="Astronomy Engagement Events",
                caption="Four of the first ALMA antennas at the Array Operations Site (AOS). Credit: ESO/José Francisco Salgado (josefrancisco.org)",
                link_value=link("Events", target="/astronomy-outreach"),
            ),
        ),
    ]
    add_page(
        home,
        "PublicEngagementPage",
        "public-engagement",
        "Public Engagement",
        hero_image="images/outreach/background-principal.jpg",
        hero_image_caption="The Atacama Large Millimeter/submillimeter Array (ALMA) ranged across the unearthly landscape. Credit: ESO/B. Tafreshi",
        body=body,
    )


def build_professional_development(home: Node) -> None:
    group_intro = {
        "indigenous": "<p><strong>What is this group about?</strong> This group focuses on exploring the intersection of Indigenous knowledge systems and modern astronomy. We aim to bridge the gap between traditional wisdom and scientific discovery, encouraging the integration of Indigenous perspectives in astronomy.</p><p><strong>How to join:</strong> If you are passionate about learning from Indigenous cultures and want to co-create pathways in advancing inclusive astronomy, join us! We welcome researchers, educators, and advocates who wish to explore and promote the valuable contributions of indigenous peoples to the understanding of the universe. Whether you are an academic, a member of an Indigenous community, or just someone who wants to learn more, your voice and expertise are vital.</p>",
        "inclusion": "<p><strong>What is this group about?</strong> The goal of this group is to ensure that everyone, regardless of background, has access to the wonders of astronomy. We are committed to promoting inclusivity within the field and addressing barriers faced by underrepresented groups. This includes creating opportunities for individuals from diverse backgrounds to engage with astronomy, from education to professional development.</p><p><strong>How to join:</strong> If you believe in the power of inclusion and want to help build a community where everyone feels represented in the field of astronomy, we invite you to participate. This group is open to anyone who wants to create a more inclusive environment, whether through outreach, research, or policy advocacy. Join us in making astronomy a field for all.</p>",
        "language": "<p><strong>What is this group about?</strong> Language is a powerful tool in shaping how we understand the world. In this group, we focus on the importance of language diversity in the sciences, particularly in astronomy. We aim to challenge the dominance of English and explore how other languages can be used to communicate astronomical knowledge, promoting greater accessibility and inclusion worldwide.</p><p><strong>How to join:</strong> If you're passionate about language and its role in shaping our understanding of the universe, this group is for you. Whether you're a linguist, an educator, a scientist, or simply someone who believes in the importance of linguistic diversity in science, your input is essential. Join us in promoting the use of diverse languages in the astronomical community.</p>",
        "ai": "<p><strong>What is this group about?</strong> Artificial Intelligence (AI) is rapidly becoming an integral part of how humans gather and interact with information. The growing prominence of AI has sparked many debates about ethics, the misinformation landscape, and the future of science communication itself.</p><p><strong>How to join:</strong> There is no stopping the integration of AI into science communication, but we can find ways to use this tool — and build our own — that improve and augment the field, rather than render it obsolete. This group aims to spark discussions surrounding AI within the field of astronomy communication. If you are interested in or concerned about the rise of AI, join us as we investigate ways to navigate this new terrain.</p>",
    }
    body = [
        block(
            "content_card",
            card(
                "Professional Development",
                "We work to empower the professional astronomy and astronomy communicator community by providing continuous development opportunities. Through resources, events, and programs, we support the professionalization of science communication and foster the growth of skills and networks within astronomy.",
                card_type="secondary",
                full_width=True,
            ),
        ),
        block(
            "image_card_grid",
            {
                "heading": "Communicating Astronomy with the Public",
                "description": "Communicating Astronomy with the Public (CAP) is a key initiative of the International Astronomical Union's Office for Astronomy Outreach (IAU OAO), done in collaboration with the IAU Commission C2 – Communicating Astronomy with the Public. It encompasses various projects, including the CAP Conference, the CAP Journal, CAP Academy, and the CAP Community of Practice. These efforts aim to enhance the global knowledge exchange, improve science communication practices, and promote inclusive and accessible sharing of astronomy with diverse audiences. CAP is a core part of the OAO’s mission to bridge the gap between the scientific community and the public.",
                "items": [
                    {
                        "title": "CAP Conference",
                        "image": image("images/bao_cap26.png"),
                        "alt_text": "Invited speaker for the sub-theme “Outreach and Informal Education,” Norio Kaifu, Professor Emeritus of the National Astronomical Observatory of Japan (NAOJ) Advisor to the IAU, writer, and lecturer. CAP 2018",
                        "link": link(
                            "", url="https://capconferences.org/", new_tab=True
                        ),
                        "hide_title": False,
                    },
                    {
                        "title": "CAP Academy",
                        "image": image("images/cap-training-01.jpg"),
                        "alt_text": "The Communicating Astronomy with the Public Journal (CAPj) is a free peer-reviewed journal for astronomy communicators.",
                        "link": link(),
                        "hide_title": False,
                    },
                    {
                        "title": "CAP Journal",
                        "image": image("images/cap-j.png"),
                        "alt_text": "Cover of the CAP Journal showing a representation of astronomical outreach.",
                        "link": link(
                            "", url="https://www.capjournal.org/", new_tab=True
                        ),
                        "hide_title": False,
                    },
                    {
                        "title": "CAP Community of Practice",
                        "image": image("images/cap-working-group-inclusive.png"),
                        "alt_text": "Students join the Kottamai Observatory staff for two open days organised in the context of NameExoWorlds 2022 on 18 and 19 November 2022, in Cairo, Egypt.",
                        "link": link(),
                        "hide_title": False,
                    },
                ],
            },
        ),
        block(
            "section_heading",
            {
                "heading": "CAP Community of Practice Discord Server",
                "anchor_id": "",
                "text": "<p>The CAP Community of Practice Discord is a vibrant global hub for astronomy communicators, educators, and National Outreach Coordinators (NOCs). Our mission is to foster collaboration, professional growth, and the exchange of best practices in astronomy communication.</p><p>We aim to provide resources, promote the professionalisation of science communication, and empower our community to use astronomy as a tool for education, inclusion, and societal impact. Through shared learning, peer support, and global collaboration, we are building a stronger, more connected network of science communicators.</p><p>Join us in shaping the future of astronomy outreach — together, we make the universe more accessible and meaningful to all.</p>",
            },
        ),
        block(
            "group_cards",
            {
                "heading": "",
                "text": "",
                "groups": [
                    {
                        "name": "Indigenous Studies in Astronomy",
                        "image": image(
                            "images/professional-development/work-group-1.jpg"
                        ),
                        "description": group_intro["indigenous"],
                        "apply_url": "",
                    },
                    {
                        "name": "Inclusion and Community in Astronomy",
                        "image": image("images/professional-development/philmic.png"),
                        "description": group_intro["inclusion"],
                        "apply_url": "",
                    },
                    {
                        "name": "Breaking Language Barriers",
                        "image": image("images/professional-development/langsyria.png"),
                        "description": group_intro["language"],
                        "apply_url": "",
                    },
                    {
                        "name": "The Use of AI in Astronomy Engagement",
                        "image": image("images/professional-development/ia-oao.jpeg"),
                        "description": group_intro["ai"],
                        "apply_url": "",
                    },
                ],
            },
        ),
        block(
            "section_heading",
            {
                "heading": "OAO Astronomy Communication Fellowship",
                "anchor_id": "naoj-program",
                "text": "",
            },
        ),
        block(
            "feature_callout",
            {
                "heading": "Open Call Coming Soon!",
                "text": "This programme invites an astronomy communication researcher or practitioner to work alongside the IAU Office for Astronomy Outreach for one year. Fellows will build skills while engaging in IAU OAO and NAOJ public engagement and educational programming. This non-remunerated fellowship may be carried out as partial fulfillment of a master's degree programme or similar opportunity. The OAO will coordinate with home institutions to ensure tasks and deliverables carried out during the fellowship align with the mission and vision of all involved. More information about this opportunity will be made available on this page in the coming months.",
                "image": image("images/professional-development/andrea_fellow.jpg"),
                "image_alt": "Previous intern, Andrea Girolamodibari, at the OAO during the 2024 IAU General Assembly in Cape Town, South Africa.",
                "link": link(),
                "animated": False,
                "theme": "primary",
            },
        ),
        block(
            "parallax",
            parallax(
                "Visit Our World",
                "images/professional-development/background-secondary.jpg",
                caption="Clouds over the New Technology Telescope (NTT). Credit: Y. Beletsky (LCO)/ESO",
                link_value=link("Events", target="/astronomy-outreach"),
            ),
        ),
    ]
    add_page(
        home,
        "ProfessionalDevelopmentPage",
        "professional-development",
        "Professional Development",
        hero_image="images/professional-development/background.jpg",
        hero_image_alt="The Milky Way arcs across this 360-degree panorama of the night sky above ESO's Paranal Very Large Telescope.",
        hero_image_caption="The Milky Way arcs across this 360-degree panorama of the night sky above ESO's Paranal Very Large Telescope. Credit: ESO/H.H. Heyer",
        body=body,
    )


GLOBAL_PROJECTS = {
    "100-hours-of-astronomy": {
        "title": "100 Hours of Astronomy",
        "hero": "images/global-programs/100-hours/background.jpg",
        "hero_caption": "100 Hours of Astronomy Banner",
        "description": "100 Hours of Astronomy is a yearly global celebration organised by the Office for Astronomy Outreach (OAO) that invites people of all ages and backgrounds to come together and connect with the night sky — and with the science that helps us understand it.",
        "gallery_heading": "Gallery: 100 Hours of Astronomy",
        "gallery_text": "Everyone, from amateur astronomers to educators and enthusiasts, is invited to propose an event and take part in this global celebration of the night sky",
        "activities_heading": "Main activities and events 100 Hours of Astronomy",
        "activities_anchor": "main-activities-and-events-100-hours-of-astronomy",
        "calendar_name": "100 Hours of Astronomy",
    },
    "women-and-girls-in-astronomy": {
        "title": "Women and Girls in Astronomy",
        "hero": "images/global-programs/bg-women-and-girls.jpg",
        "description": "Every year, Women and Girls in Astronomy brings together people from around the world to celebrate and highlight the contributions of women and girls to astronomy. Through this Global Theme, the IAU Office for Astronomy Outreach aims to inspire the next generation of future scientists and engineers, promote gender equity in science, and foster a more inclusive astronomical community. All over the world, people can engage in workshops, talks and hands-on events, connecting stories and discoveries that remind us the Universe is open to everyone.",
        "gallery_heading": "Gallery: Women And Girls In Astronomy",
        "gallery_text": "",
        "activities_heading": "Main activities and events Women and girls in astronomy",
        "activities_anchor": "main-activities-and-events-women-and-girls-in-astronomy",
        "calendar_name": "Women and Girls in Astronomy",
    },
    "dark-and-quiet-skies": {
        "title": "Dark and Quiet Skies",
        "hero": "images/global-programs/dark-and-quiet-skies/dark-skies-bg.jpg",
        "description": "Dark and Quiet Skies is a global theme that raises awareness about the urgent need to preserve our night skies, both dark and quiet. While these two elements are closely connected, they represent different challenges. Protecting dark skies means reducing artificial light at night across the electromagnetic spectrum through public policy, legal frameworks, community activism, and education. More recently, dark sky protection has also included the protection of the night sky from optical and infrared impacts (such as trails seen in images) resulting from the growing number of satellites in Low Earth Orbit.",
        "gallery_heading": "Gallery: Dark and Quiet Skies",
        "gallery_text": "",
        "activities_heading": "Main activities and events Dark and Quiet Skies",
        "activities_anchor": "main-activities-and-events-dark-and-quiet-skies",
        "calendar_name": "Dark and Quiet Skies",
    },
    "inclusive-astronomy-communication": {
        "title": "Inclusive Astronomy Communication",
        "hero": "images/coming_soon_2.jpg",
        "description": "From the perspective of astronomy communication, and particularly through the efforts of the Office for Astronomy Outreach (OAO), we can collectively explore a more inclusive and open approach to astronomy. The OAO works to connect and support scientists, educators, and communicators to generate resources, share experiences, and adapt astronomy to cultural and linguistic diversity in today’s context. By encouraging collaboration and strengthening local initiatives, outreach efforts can extend beyond traditional boundaries, into classrooms and communities worldwide, and beyond, to the growing network of digital spaces.",
        "gallery_heading": "Gallery: Inclusive Astronomy Communication",
        "gallery_text": "Astronomy for All",
        "activities_heading": "Information, main activities and events Inclusive Astronomy Communication",
        "activities_anchor": "main-activities-and-events-inclusive-astronomy-communication",
        "calendar_name": "Inclusive Astronomy Communication",
    },
    "meet-the-iau-astronomers": {
        "title": "Meet the IAU Astronomers!",
        "hero": "images/global-programs/meet-the-iau-astronomers/background.jpg",
        "hero_caption": "On 2 July 2019 a total solar eclipse passed over ESO’s La Silla Observatory in Chile. Credit: ESO/P. Horálek",
        "description": "Meet the IAU Astronomers! is a bridge between the public and IAU astronomers. Through this programme, the OAO aims to make the science of the IAU accessible to a wider public.",
        "gallery_heading": "Gallery: Meet the IAU Astronomers!",
        "gallery_text": "",
        "activities_heading": "Main activities and events Meet the IAU Astronomers!",
        "activities_anchor": "main-activities-and-events-meet-the-iau-astronomers",
        "calendar_name": "Meet the IAU Astronomers",
    },
}


def build_global_projects(home: Node) -> None:
    container = add_page(
        home,
        "SectionPage",
        "global-projects",
        "Global Projects",
        hero_title="Global Projects and Themes",
    )
    for slug, info in GLOBAL_PROJECTS.items():
        body = [
            block("api_items", {"start": 0, "end": 2}),
            block(
                "api_gallery",
                {
                    "heading": info["gallery_heading"],
                    "anchor_id": "",
                    "text": info["gallery_text"],
                },
            ),
            block("table_of_contents"),
            block("api_items", {"start": 2, "end": 6}),
            block(
                "api_activities",
                {
                    "heading": info["activities_heading"],
                    "anchor_id": info["activities_anchor"],
                },
            ),
            block("api_items", {"start": 6, "end": None}),
        ]
        if slug == "inclusive-astronomy-communication":
            body.append(
                block(
                    "section_heading",
                    {
                        "heading": "Inclusive Astronomy Resources",
                        "anchor_id": "resources-inclusive-astronomy-communication",
                        "text": "",
                    },
                )
            )
            body.extend(
                resource_block(group) for group in ("research", "events", "education")
            )
        body.append(
            block(
                "calendar_notice",
                {
                    "calendar_name": info["calendar_name"],
                    "notice": snippet_pk("calendarupdatenotice", "default"),
                },
            )
        )
        add_page(
            container,
            "GlobalProjectPage",
            slug,
            info["title"],
            api_page_type=slug,
            hero_image=info["hero"],
            hero_image_caption=info.get("hero_caption", ""),
            seo_title=info["title"],
            search_description=info["description"],
            body=body,
        )


NOCS_REGIONS = [
    ("africa", "Africa"),
    ("asia", "Asia"),
    ("europe", "Europe"),
    ("oceania", "Oceania"),
    ("americas", "Americas"),
]


def build_nocs(home: Node) -> None:
    body = [
        block(
            "rich_text",
            "<p>The National Outreach Coordinator (NOC) network is a global initiative of the International Astronomical Union (IAU) dedicated to making astronomy accessible to diverse audiences around the world. Representing over 120 nations, NOCs serve as national points of contact for astronomy communication, bridging local communities with international programs and fostering collaboration on a global scale. Beyond sharing astronomy-related news and implementing IAU Office for Astronomy Outreach (OAO) projects at a national level, NOCs play a crucial role in creating opportunities for education, cultural exchange, and public engagement. Through their efforts, astronomy becomes a powerful tool to connect people across different backgrounds, inspiring curiosity and a deeper understanding of the Universe. In return, they receive support from the IAU OAO, including funding opportunities, access to international resources, and the strength of a global network of communication professionals working together to bring the wonders of the astronomy for everyone.</p>",
        ),
        block(
            "parallax",
            parallax(
                "Together, the NOCs create opportunities for cultural exchange, education and engagement, making astronomy accessible to diverse audiences across the globe.",
                "images/nocs-network/background-secondary.jpg",
            ),
        ),
        block(
            "faq",
            {
                "heading": "",
                "anchor_id": "",
                "entries": faq_refs("noc", [key for key, _q, _a in NOC_FAQ]),
            },
        ),
        block(
            "world_regions",
            {
                "heading": "World Regions",
                "regions": [
                    {"name": name, "slug": slug} for slug, name in NOCS_REGIONS
                ],
            },
        ),
        block(
            "content_card",
            card(
                "NOCs Funding Scheme",
                "The NOC Funding Scheme is a dedicated grant system to support public engagement initiatives led by IAU National Outreach Coordinators. Administered by the IAU Office for Astronomy Outreach, the NOCs Funding Scheme provides a maximum of 5000 EUR to projects presented as a joint activity between nations, to bolster international cooperation. The funding scheme supports NOC-led actions that touch upon the OAO Strategic Actions as directed by Goal 4 of the IAU Strategic Plan 2020-2030.",
                card_type="primary",
                image_legacy="images/nocs-network/astronomy-global-project.jpg",
                image_alt="A group of Ethiopian schoolchildren in uniform watch with enthusiasm as a classmate, standing on a chair, looks through an astronomical telescope mounted on a wooden tripod. A curly-haired instructor guides the activity, ensuring that the students understand how to use the telescope.",
                image_caption="Activity in Ethiopia in the framework of the 100 Hours of Astronomy Global Project. Credit: IAU100",
            ),
        ),
        block(
            "content_card",
            card(
                "More Information",
                "<p>The IAU Office for Astronomy Outreach (IAU OAO) is dedicated to engaging the public in astronomy through access to astronomical information and communication of the science of astronomy. The OAO is responsible for managing and maintaining the IAU National Outreach Coordinator (NOC) network, including the NOCs Funding Scheme.</p><p>If you have any questions you can contact us by email: <a href='mailto:public@oao.iau.org'>public@oao.iau.org</a></p>",
                card_type="transparent",
                image_legacy="images/nocs-network/background.png",
                image_alt="A group of young girls with solar protection glasses look toward the Sun in an open field.",
                image_caption="Copyright: 100 Hours of Astronomy, India, Neelam Mishra.",
            ),
        ),
    ]
    nocs = add_page(
        home,
        "NOCsNetworkPage",
        "nocs-network",
        "NOCs Network",
        hero_title="National Outreach Coordinators Network",
        body=body,
    )
    for slug, name in NOCS_REGIONS:
        add_page(
            nocs,
            "NOCsRegionPage",
            slug,
            name,
            hero_title=f"National Outreach Coordinators - {name}",
            hero_image="images/nocs-network/region/background-principal.jpg",
            hero_image_alt="The Milky Way galaxy arching above the platform of ESO's Very Large Telescope",
            hero_image_caption="The Milky Way galaxy arching above the platform of ESO's Very Large Telescope (VLT) on Cerro Paranal, Chile. Credit: John Colosimo (colosimophotography.com)/ESO",
            body=region_body(),
        )


def region_body() -> list:
    return [
        block(
            "content_card",
            card(
                "Celebrating Astronomy around the world, one story at a time",
                "The International Astronomical Union (IAU) Office for Astronomy Outreach (OAO) is the IAU central coordination and dissemination point for astronomy outreach activities taking place around the world. To support projects at the level of a nation, territory, or country, the IAU OAO created the network of IAU National Outreach Coordinators (NOC): volunteers with extensive experience in public outreach, acting as the outreach representative of the IAU in their respective communities.",
                card_type="secondary",
                full_width=True,
            ),
        ),
        block("api_region_directory", None),
        block(
            "rich_text",
            "<p><strong>Note:</strong> Places not mentioned here are those that, at the present moment, do not have an official IAU National Outreach Coordinator (NOC). If you are interested in applying for the NOC position, please contact the IAU Office for Astronomy Outreach via <a href='mailto:public@oao.iau.org'>public@oao.iau.org</a> for further information.</p>",
        ),
        block(
            "parallax",
            parallax(
                "Visit Our World",
                "images/nocs-network/region/background-secondary.jpg",
                subtitle="Astronomy Engagement Events",
                caption="Celestial conjunction: the Moon, Venus and Jupiter - Very Large Telescope (VLT) observatory at Paranal. Credit: ESO/Y. Beletsky",
                link_value=link("Events", target="/astronomy-outreach"),
            ),
        ),
    ]


def build_astronomy_outreach(home: Node) -> None:
    body = [
        block(
            "content_card",
            card(
                "Welcome to the Astronomy Events Page",
                OUTREACH_WELCOME,
                card_type="secondary",
                full_width=True,
            ),
        ),
        block("content_card", events_submit_card()),
        map_banner_link(),
        block(
            "content_card",
            card(
                "",
                "<h4>Here you can:</h4><ul><li><strong>Register your event:</strong> Anyone can share a public astronomy event. Once submitted, it will be published on this page after been reviewed by OAO.</li><li><strong> Search for events:</strong> Use the search tool to find activities near you, in your country, or by topic.</li></ul>",
                card_type="primary",
            ),
        ),
        block(
            "api_events",
            {"heading": "Upcoming Astronomy Events", "anchor_id": "eventsList"},
        ),
    ]
    outreach = add_page(
        home,
        "AstronomyOutreachPage",
        "astronomy-outreach",
        "Astronomy Engagement Events",
        hero_image="images/astronomy-outreach-map/background.jpg",
        hero_image_caption=ASTRONOMY_OUTREACH_CAPTION,
        extra={"events_per_page": 18},
        body=body,
    )

    events = add_page(outreach, "SectionPage", "events", "Events")
    add_page(
        events,
        "EventRegisterPage",
        "register",
        "Register your event",
        hero_title="Astronomy Engagement Events",
        hero_image="images/astronomy-outreach-map/background.jpg",
        hero_image_caption=ASTRONOMY_OUTREACH_CAPTION,
        body=[
            events_banner_link("/astronomy-outreach"),
            map_banner_link(),
        ],
    )

    add_page(
        outreach,
        "EventsMapPage",
        "map",
        "Astronomy Events Map",
        hero_title="Astronomy Engagement Events",
        hero_image="images/astronomy-outreach-map/background.jpg",
        hero_image_caption=ASTRONOMY_OUTREACH_CAPTION,
        body=[
            block(
                "content_card",
                card(
                    "Welcome to the Astronomy Events Map",
                    OUTREACH_WELCOME,
                    card_type="secondary",
                    full_width=True,
                ),
            ),
            block("content_card", events_submit_card()),
            events_banner_link("/astronomy-outreach"),
            block("api_event_map", None),
        ],
    )


def build_coming_soon(home: Node) -> None:
    for slug, title in (
        ("education", "Education"),
        ("ask-a-question", "Ask a Question"),
        ("infographics", "Infographics"),
    ):
        add_page(
            home,
            "ComingSoonPage",
            slug,
            title,
            hero_title="Coming Soon",
            hero_subtitle=COMING_SOON_SUBTITLE,
            hero_image="images/coming_soon_2.jpg",
            hero_image_caption=ALMA_CAPTION,
            extra={"button_label": "Go to Home", "button_url": "/"},
        )


def build_rules(home: Node) -> None:
    ideas = [
        (
            "🌌 Find “Your” Star and Make It Yours",
            "Choose a star using a sky map or app, one that feels meaningful to you. Visit it often, mark special dates, and let it quietly carry your story through time.",
        ),
        (
            "📖 Discover the Stories Behind the Stars",
            "Explore how cultures around the world have named and understood the stars through myths, traditions, and science.",
        ),
        (
            "🔭 Join Your Local Astronomy Community",
            "Clubs, observatories, and planetariums offer stargazing events and activities where you can learn, share, and even contribute to real discoveries.",
        ),
        (
            "🎨 Create Your Own Cosmic Tribute",
            "Write a poem, compose a song, paint, or name a creative project after a star that inspires you. Art has always been a bridge between humanity and the sky.",
        ),
        (
            "🌍 Support Astronomy and Space Exploration",
            "Support programs that bring astronomy to schools and communities and help inspire future generations of sky-watchers and scientists.",
        ),
        (
            "🔎 Take Part in Citizen Science Projects",
            "Join global projects like NASA Citizen Science, Globe at Night, or Galaxy Zoo to contribute to real astronomical research.",
        ),
        (
            "🌠 Explore Astronomy Through Language",
            "Languages shape the way we see the universe. Some cultures describe celestial objects differently, highlighting aspects that Western astronomy often overlooks. You could explore how different languages talk about the sky or even learn an astronomical term from an originating culture.",
        ),
        (
            "✨ Share the Sky With Others",
            "Perhaps the most meaningful way to celebrate the stars is to share them. Host a stargazing night, tell stories about the constellations, or simply spend a quiet moment looking up with someone you love. The sky belongs to all of us, and every time we look up together, we become part of its story.",
        ),
    ]
    body = [
        block("api_items", {"start": 0, "end": 2}),
        block("api_gallery", {"heading": "Gallery", "anchor_id": "", "text": ""}),
        block("table_of_contents"),
        block("api_items", {"start": 2, "end": None}),
        block(
            "idea_cards",
            {
                "heading": "🌟 Ways to Connect With the Night Sky Without Naming a Star",
                "anchor_id": "ways-to-connect-with-the-night-sky-without-naming-a-star",
                "intro": "<p>For many, the desire to name a star comes from a deeply emotional place: a way to honour someone special, mark a significant moment, or create a lasting connection with the Universe. While stars already have official names and designations, there are beautiful and meaningful ways to celebrate the cosmos and make it part of your story. Here are some of our best ideas:</p>",
                "ideas": [{"title": t, "description": d} for t, d in ideas],
            },
        ),
        block(
            "faq",
            {
                "heading": "Frequently Asked Questions",
                "anchor_id": "frequently-asked-questions",
                "entries": faq_refs("rules", [key for key, _q, _a in RULES_FAQ]),
            },
        ),
        block(
            "parallax",
            parallax(
                "The sky belongs to everyone, no one can buy or sell it",
                "images/outreach/background-secondary.png",
                caption="The first four antennas of the ALMA array at the operations site (AOS), located at an altitude of 5000 meters on the Chajnantor plain, in the Second Region of Chile. Credit: ESO/José Francisco Salgado (josefrancisco.org)",
            ),
        ),
    ]
    add_page(
        home,
        "ApiContentPage",
        "rules-to-name-a-star",
        "Rules to Name a Star",
        hero_title="Naming Stars",
        hero_image="images/banner-rules-to-name-a-start.jpg",
        api_page_type="rules-to-name-a-star",
        seo_title="Rules to Name a Star",
        search_description="Official star names are approved only by the International Astronomical Union (IAU), and there are strict rules in place to ensure these names respect cultural heritage, astronomy traditions, and scientific clarity.",
        body=body,
    )


def build_pluto_qa(home: Node) -> None:
    add_page(
        home,
        "ApiContentPage",
        "pluto-qa",
        "Pluto QA",
        hero_title="Pluto QA",
        hero_image="images/pluto-qa/bg-pluto-qa.jpg",
        hero_image_caption="Artist's impression of how the surface of Pluto might look, according to one of the two models that a team of astronomers has developed to account for the observed properties of Pluto’s atmosphere, as studied with CRIRES. The image shows patches of pure methane on the surface. At the distance of Pluto, the Sun appears about 1,000 times fainter than on Earth.",
        api_page_type="pluto-qa",
        seo_title="Pluto QA",
        search_description="Pluto QA is an educational project that provides a comprehensive set of resources and activities to help students and educators learn about Pluto, the dwarf planet in our solar system. The project includes interactive content, videos, quizzes, and hands-on activities designed to engage learners of all ages in exploring the fascinating world of Pluto.",
        body=[
            block(
                "api_gallery",
                {"heading": "Gallery: Pluto QA", "anchor_id": "", "text": ""},
            ),
            block("api_items", {"start": 0, "end": None}),
        ],
    )


def build_comet(home: Node) -> None:
    comet = add_page(home, "SectionPage", "comet-3I", "Comet 3I/ATLAS")
    add_page(
        comet,
        "ApiContentPage",
        "ATLAS",
        "3I/ATLAS",
        hero_subtitle="IAU Global Outreach Campaign 2025-2026",
        hero_image="images/3iatlas/bg-3iatlas.jpg",
        hero_image_caption="NASA's Hubble Space Telescope reobserved interstellar comet 3I/ATLAS Nov. 30, with its Wide Field Camera 3 instrument. NASA, ESA, STScI, D. Jewitt (UCLA), M.-T. Hui (Shanghai Astronomical Observatory). Image Processing: J. DePasquale (STScI)",
        api_page_type="comet-atlas",
        seo_title="Comet 3I/ATLAS",
        search_description="3I/ATLAS is an interstellar object a small body that does not belong to our Solar System and is passing through it from elsewhere in the Milky Way. It is only the third confirmed interstellar object ever observed. In terms of appearance and behaviour, 3I/ATLAS looks and behaves like a typical comet from the outer Solar System.",
        body=[
            block(
                "api_gallery",
                {"heading": "Gallery: 3I/ATLAS", "anchor_id": "", "text": ""},
            ),
            block("api_items", {"start": 0, "end": None}),
        ],
    )


def build_contact(home: Node) -> None:
    add_page(
        home,
        "ContactPage",
        "contact",
        "Contact Us",
        hero_image="images/contact/background-principal.png",
        hero_image_caption="The Atacama Large Millimeter/submillimeter Array (ALMA), an international astronomical facility, is a collaboration between Europe, North America and East Asia in cooperation with the Republic of Chile. Credit: ESO/S. Guisard",
        body=[
            block(
                "rich_text",
                "<p>We'd love to hear from you. Reach out to our team or visit us.</p>",
            ),
            block(
                "info_card",
                {
                    "heading": "Our Location",
                    "subheading": "Visit our main office",
                    "text": "<p>310 South Building, National Astronomical Observatory of Japan</p><p>2-21-1 Osawa, Mitaka, Tokyo, 181-8588, Japan</p>",
                    "emails": [],
                },
            ),
            block(
                "info_card",
                {
                    "heading": "Contact Information",
                    "subheading": "General Enquiries, Submissions, Sponsorships, and Partnerships",
                    "text": "",
                    "emails": [
                        {
                            "label": "General enquiries",
                            "email": snippet_pk("contactemail", "public"),
                        },
                        {
                            "label": "National outreach coordinators",
                            "email": snippet_pk("contactemail", "noc"),
                        },
                        {
                            "label": "CAP Journal",
                            "email": snippet_pk("contactemail", "capjournal"),
                        },
                    ],
                },
            ),
            block(
                "map_embed",
                {
                    "title": "OAO Location",
                    "embed_url": "https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d8988.832896791404!2d139.5246092254684!3d35.67514945662409!2m3!1f0!2f0!3f0!3m2!1sen!2sus!4f13.1!3m3!1m2!1s0x6018effac9796751%3A0xf3f7992baa46c481!2sNational%20Astronomical%20Observatory%20of%20Japan!5e0!3m2!1sen!2sus!4v1739164726036!5m2!1sen!2sus",
                },
            ),
        ],
    )


def build_pages() -> None:
    _counters["page"] = 2
    build_home(ROOT)
    home = ROOT.children[0]
    build_about(home)
    build_public_engagement(home)
    build_professional_development(home)
    build_global_projects(home)
    build_nocs(home)
    build_astronomy_outreach(home)
    build_coming_soon(home)
    build_rules(home)
    build_pluto_qa(home)
    build_comet(home)
    build_contact(home)


# ---------------------------------------------------------------------------
# Output


def walk_nodes(node: Node):
    for child in node.children:
        yield child
        yield from walk_nodes(child)


class Command(BaseCommand):
    help = (
        "Build content/fixtures/oao_content.json from the legacy Next.js site "
        "and copy the images it uses. Run once per process, on a checkout of "
        "the legacy repo next to this one."
    )

    def add_arguments(self, parser):
        app_dir = Path(apps.get_app_config("content").path)
        parser.add_argument(
            "--legacy",
            default=str(settings.BASE_DIR.parent / "web-site-oao" / "public"),
            help="Path to the legacy site's public/ folder (default: ../web-site-oao/public).",
        )
        parser.add_argument(
            "--out",
            default=str(app_dir / "fixtures" / "oao_content.json"),
            help="Where to write the fixture.",
        )
        parser.add_argument(
            "--media",
            default=str(Path(settings.MEDIA_ROOT) / "original_images"),
            help="Where the copied images are written (MEDIA_ROOT/original_images).",
        )

    def handle(self, *args, **options):
        global LEGACY_PUBLIC
        LEGACY_PUBLIC = Path(options["legacy"]).resolve()
        if not (LEGACY_PUBLIC / "images").is_dir():
            raise CommandError(
                f"Legacy images folder not found: {LEGACY_PUBLIC / 'images'}"
            )
        self.build(Path(options["out"]), Path(options["media"]))

    def build(self, out_path, media_dir):
        build_snippets()
        settings_record = build_site_settings()
        navigation_record = build_navigation()
        build_pages()

        settings_record["fields"] = resolve(settings_record["fields"])
        navigation_record["fields"] = resolve(navigation_record["fields"])
        page_records_out: list[dict] = []
        specific_records_out: list[dict] = []
        for node in [ROOT.children[0], *walk_nodes(ROOT.children[0])]:
            node.specific = resolve(node.specific)
            page_record, specific_record = page_records(node)
            page_records_out.append(page_record)
            specific_records_out.append(specific_record)

        # Home's numchild and the root's count are part of the page records above.
        media_dir.mkdir(parents=True, exist_ok=True)
        image_records_out = []
        for record in IMAGE_RECORDS:
            target = media_dir / record["_flat"]
            if record["_convert"]:
                with PILImage.open(record["_source"]) as opened:
                    if record["_convert"] == "PNG":
                        opened.convert("RGBA").save(target, "PNG")
                    else:
                        opened.convert("RGB").save(target, "JPEG", quality=90)
                record["fields"]["file_size"] = target.stat().st_size
            else:
                shutil.copyfile(record["_source"], target)
            image_records_out.append(
                {k: v for k, v in record.items() if not k.startswith("_")}
            )

        snippet_records_out = [
            {k: v for k, v in record.items() if not k.startswith("_")}
            for record in SNIPPET_RECORDS
        ]

        fixture = [
            *image_records_out,
            *snippet_records_out,
            settings_record,
            navigation_record,
            *page_records_out,
            *specific_records_out,
        ]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        self.stdout.write(f"Wrote {out_path} ({len(fixture)} records)")
        self.stdout.write(
            f"  pages: {len(page_records_out)}  images: {len(image_records_out)}  snippets: {len(snippet_records_out)}"
        )
        if MISSING_IMAGES:
            self.stdout.write("Missing legacy images (left empty in the CMS):")
            for path in sorted(set(MISSING_IMAGES)):
                self.stdout.write(f"  - {path}")
        for message in WARNINGS:
            self.stdout.write(f"WARNING: {message}")
        self.stdout.write(
            "Next: python manage.py loaddata content/fixtures/oao_content.json "
            "(this build does not load content into the database)"
        )
