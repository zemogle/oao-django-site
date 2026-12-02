"""Event registration form (legacy components/RegisterForm).

The form is a Django form hosted by the EventRegisterPage. Submitted data is
posted to the OAO API as ``event[...]`` fields, as the legacy site did. The
Wagtail forms module (FormPage) is not used, because it has no file upload
and cannot offer choices that come from the API.
"""

from django import forms

MAX_IMAGE_BYTES = 1024 * 1024
LOCATION_CHOICES = [
    ("in_person", "In person"),
    ("online", "Online"),
    ("hybrid", "Hybrid"),
]
IAU_MEMBER_CHOICES = [("2", "No"), ("1", "Yes")]


def _required(message):
    return {"required": message}


class EventRegistrationForm(forms.Form):
    name = forms.CharField(
        label="Name of Event",
        min_length=3,
        max_length=255,
        error_messages={
            **_required(
                "The name of the event is required and must have at least 3 characters."
            ),
            "min_length": "The name of the event is required and must have at least 3 characters.",
        },
    )
    city = forms.CharField(
        label="City",
        help_text="Filled in automatically from the address, but you can edit it.",
        error_messages=_required("You need to add a city"),
    )
    country = forms.CharField(
        label="Country",
        help_text="Filled in automatically from the address.",
        error_messages=_required("The country is required."),
    )
    latitude = forms.CharField(required=False, widget=forms.HiddenInput)
    longitude = forms.CharField(required=False, widget=forms.HiddenInput)
    brief_description = forms.CharField(
        label="Brief Description (max 500 characters)",
        help_text="Topics covered, language(s), target audience, national or global, and any reservations.",
        widget=forms.Textarea(attrs={"rows": 4}),
        min_length=10,
        max_length=500,
        error_messages={
            **_required(
                "Brief description is required and must have at least 10 characters."
            ),
            "min_length": "Brief description is required and must have at least 10 characters.",
            "max_length": "Brief description cannot exceed 500 characters.",
        },
    )
    start_date = forms.DateField(
        label="Start Date",
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={
            **_required("Start date is required."),
            "invalid": "Start date must be a valid date.",
        },
    )
    end_date = forms.DateField(
        label="End Date",
        widget=forms.DateInput(attrs={"type": "date"}),
        error_messages={
            **_required("End date is required."),
            "invalid": "End date must be a valid date.",
        },
    )
    website = forms.URLField(
        label="Event Website or Webpage",
        help_text="A webpage or a social media post about the event. We cannot list the event without a valid link.",
        error_messages={
            "invalid": "A valid URL is required for the event website.",
            **_required("A valid URL is required for the event website."),
        },
    )
    event_image = forms.FileField(
        label="Image of your event",
        help_text="The promotional image of your event (maximum 1 MB).",
        error_messages=_required("The event image is required."),
    )
    organizer = forms.CharField(
        label="Organising Institution",
        help_text="The institution you represent. If none, write 'Freelance'.",
        min_length=3,
        error_messages={
            **_required(
                "Organizer's name is required and must have at least 3 characters."
            ),
            "min_length": "Organizer's name is required and must have at least 3 characters.",
        },
    )
    contact_name = forms.CharField(
        label="Contact Name",
        help_text="Your first and last names, so your audience can contact you.",
        min_length=3,
        error_messages={
            **_required(
                "Contact name is required and must have at least 3 characters."
            ),
            "min_length": "Contact name is required and must have at least 3 characters.",
        },
    )
    contact_email = forms.EmailField(
        label="Contact Email",
        help_text="So your audience can contact you.",
        error_messages={
            **_required("A valid contact email is required."),
            "invalid": "A valid contact email is required.",
        },
    )
    location_of_event = forms.ChoiceField(
        label="Location of event",
        help_text="Where the event will take place.",
        choices=[("", "---------"), *LOCATION_CHOICES],
        error_messages={
            **_required("A valid event location type is required."),
            "invalid_choice": "A valid event location type is required.",
        },
    )
    keywords = forms.CharField(
        label="Keywords",
        help_text="Two or three words, separated by commas, e.g. women in astronomy, astronomy for all, STEM.",
        error_messages=_required("At least one keyword is required"),
    )
    categories = forms.MultipleChoiceField(
        label="Category or Type of Event",
        widget=forms.SelectMultiple,
        error_messages=_required("At least one category is required"),
    )
    participants = forms.IntegerField(
        label="Number of participants",
        help_text="How many people you expect will attend.",
        min_value=1,
        error_messages={
            **_required("There must be at least one participant."),
            "min_value": "There must be at least one participant.",
        },
    )
    is_iau_member = forms.ChoiceField(
        label=(
            "Are you a member of the IAU National Outreach Coordinator network at "
            "the Office for Astronomy Outreach?"
        ),
        choices=IAU_MEMBER_CHOICES,
        error_messages=_required("IAU member status is required."),
    )
    iau_member = forms.ChoiceField(
        label="Select your NOC",
        required=False,
        error_messages=_required("IAU member status is required."),
    )

    def __init__(self, *args, categories=(), countries=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categories"].choices = [
            (str(item["id"]), item["name"]) for item in categories
        ]
        self.fields["iau_member"].choices = [("", "---------")] + [
            (str(item["id"]), item["name"]) for item in countries
        ]

    def clean_event_image(self):
        image = self.cleaned_data["event_image"]
        if image.size > MAX_IMAGE_BYTES:
            raise forms.ValidationError(
                "The file is too large. Maximum allowed is 1MB."
            )
        if not (getattr(image, "content_type", "") or "").startswith("image/"):
            raise forms.ValidationError("The event image must be an image file.")
        return image

    def clean_keywords(self):
        keywords = [part.strip() for part in self.cleaned_data["keywords"].split(",")]
        keywords = [keyword for keyword in keywords if keyword]
        if not keywords:
            raise forms.ValidationError("At least one keyword is required")
        return keywords

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "End date must be after the start date.")
        if cleaned.get("is_iau_member") == "1":
            if not cleaned.get("iau_member"):
                self.add_error("iau_member", "Select your NOC")
        else:
            cleaned["iau_member"] = "0"
        return cleaned

    def api_fields(self):
        """(key, value) pairs in the shape the OAO API expects for a new event."""
        data = self.cleaned_data
        pairs = [
            ("event[name]", data["name"]),
            ("event[brief_description]", data["brief_description"]),
            ("event[city]", data["city"]),
            ("event[contact_email]", data["contact_email"]),
            ("event[contact_name]", data["contact_name"]),
            ("event[country]", data["country"]),
            ("event[end_date]", data["end_date"].isoformat()),
            ("event[latitude]", data.get("latitude") or ""),
            ("event[location_of_event]", data["location_of_event"]),
            ("event[longitude]", data.get("longitude") or ""),
            ("event[organizer]", data["organizer"]),
            ("event[participants]", str(data["participants"])),
            ("event[iau_member]", data["iau_member"]),
            ("event[start_date]", data["start_date"].isoformat()),
            ("event[website]", data["website"]),
        ]
        pairs += [("event[keywords][]", keyword) for keyword in data["keywords"]]
        pairs += [("event[categories][]", category) for category in data["categories"]]
        return pairs
