from django import forms

from courses.models import Block, Course, Objective
from courses.validators import MATHS_HELP, maths
from drafting.extraction import READERS
from drafting.fetch import FetchError, check_address
from drafting.forms import file_kind


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description", "group_word", "half_life_days", "written_answers", "written_every", "calculations",
                  "calculation_kind", "conceptual_needed", "numerical_needed", "licence"]
        labels = {"description": "Description (optional)", "group_word": "What to call a group of blocks",
                  "half_life_days": "Coverage half-life, in days",
                  "written_answers": "Ask written-answer questions",
                  "written_every": "How often to ask one",
                  "calculations": "Include calculations",
                  "calculation_kind": "What kind of calculations",
                  "conceptual_needed": "Conceptual right answers per objective",
                  "numerical_needed": "Numerical right answers per objective",
                  "licence": "Sharing terms"}
        help_texts = {
            "group_word": "Such as Week, Topic or Unit. Groups are shown as, for example, Week 1 and Week 2.",
            "half_life_days": ("How long until a right answer is worth half as much coverage. "
                               "Leave empty to turn fading off."),
            "written_answers": "Each block can override this.",
            "written_every": "At most this often, and never two in a row, wherever written answers are on.",
            "calculations": ("Adds multiple-choice calculations, written and checked by STYK as students practise, "
                             "to objectives that have something to calculate. The checks can miss mistakes. Other "
                             "questions then test ideas without sums."),
            "calculation_kind": ("Numerical questions give quantities with units. Algebra questions ask for an "
                                 "expansion, factorisation, derivative or similar, and are answered by choosing "
                                 "from options. Questions already written stay as they are."),
            "conceptual_needed": "Multiple choice, multiple answer or written. 0 to 5; you can change it for any objective.",
            "numerical_needed": "0 to 5. Used only when calculations are included.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "half_life_days": forms.NumberInput(attrs={"class": "short"}),
                   "conceptual_needed": forms.NumberInput(attrs={"class": "short"}),
                   "numerical_needed": forms.NumberInput(attrs={"class": "short"})}

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        self.fields["written_every"].required = False
        self.fields["group_word"].required = False
        self.fields["conceptual_needed"].required = False
        self.fields["numerical_needed"].required = False
        self.fields["calculation_kind"].required = False
        licence = self.fields["licence"]
        licence.required = False
        # No "---------" choice: it is always one or the other.
        licence.choices = Course._meta.get_field("licence").choices
        if self.instance.is_published:
            licence.disabled = True
            licence.help_text = "Unpublish the course to change this."
        else:
            licence.help_text = "An open licence cannot be withdrawn from people who already have a copy."

    def clean_group_word(self):
        word = " ".join(self.cleaned_data["group_word"].split())
        if not word:
            return self.instance.group_word
        if not word.replace(" ", "").replace("-", "").isalpha():
            raise forms.ValidationError("Use letters only, such as Week or Topic.")
        return word[0].upper() + word[1:]

    def clean_licence(self):
        return self.cleaned_data["licence"] or self.instance.licence

    def clean_conceptual_needed(self):
        number = self.cleaned_data["conceptual_needed"]
        return self.instance.conceptual_needed if number is None else number

    def clean_calculation_kind(self):
        return self.cleaned_data["calculation_kind"] or self.instance.calculation_kind

    def clean_numerical_needed(self):
        number = self.cleaned_data["numerical_needed"]
        return self.instance.numerical_needed if number is None else number

    def clean(self):
        data = super().clean()
        conceptual, numerical = data.get("conceptual_needed"), data.get("numerical_needed")
        if conceptual == 0 and not (data.get("calculations") and numerical):
            self.add_error("conceptual_needed", "Each objective needs at least one right answer.")
        return data

    def clean_written_every(self):
        return self.cleaned_data["written_every"] or self.instance.written_every


class BlockForm(forms.ModelForm):
    week_title = forms.CharField(required=False, max_length=120)

    class Meta:
        model = Block
        fields = ["title", "week", "section"]
        labels = {"title": "Block title"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        word = self.instance.course.group_word
        self.fields["week"].label = f"{word} (optional)"
        self.fields["week"].help_text = f"Blocks with the same number are shown together, as {word} 1, {word} 2 and so on."
        self.fields["section"].required = False
        self.fields["section"].label = "Section (optional)"
        self.fields["section"].help_text = (f"Blocks of a {word.lower()} with the same section name are shown together "
                                            "under it, which helps when there are many.")
        self.fields["week_title"].label = f"Title for that {word.lower()} (optional)"
        self.fields["week_title"].help_text = f"Shown above all the blocks of the {word.lower()}."
        self.fields["week_title"].initial = self.instance.course.week_titles.get(str(self.instance.week), "")

    def clean_section(self):
        return " ".join(self.cleaned_data["section"].split())

    def save_week_title(self):
        """Typing a title names the week. Emptying the box unnames it, unless the block has just moved."""
        week, title = self.cleaned_data["week"], self.cleaned_data["week_title"].strip()
        course = self.instance.course
        if week is None:
            return
        if title:
            course.week_titles[str(week)] = title
        elif "week" not in self.changed_data:
            course.week_titles.pop(str(week), None)
        course.save(update_fields=["week_titles"])


class AddBlockForm(forms.Form):
    """A new block from a file or a web address; or, with neither, an empty one to write by hand."""

    material = forms.FileField(
        required=False, label="A file (PDF, Word, PowerPoint, text or Markdown, up to 15 MB)",
        widget=forms.FileInput(attrs={"accept": ",".join(f".{kind}" for kind in READERS)}),
    )
    url = forms.CharField(
        required=False, max_length=2_000, label="or a web address",
        widget=forms.TextInput(attrs={"inputmode": "url", "placeholder": "https://"}),
    )
    title = forms.CharField(required=False, max_length=200, label="Title (leave empty to have one written)")
    rights = forms.BooleanField(required=False)
    whole_pdf = forms.BooleanField(
        required=False,
        label="This PDF has equations (sends the whole file, pictures included; 20 pages at most)",
    )

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rights"].label = course.rights_wording

    def clean_material(self):
        upload = self.cleaned_data["material"]
        if upload:
            self.kind = file_kind(upload)
        return upload

    def clean_url(self):
        url = self.cleaned_data["url"]
        if url:
            try:
                check_address(url)
            except FetchError as error:
                raise forms.ValidationError(str(error)) from None
        return url

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        material, url = data.get("material"), data.get("url")
        if material and url:
            raise forms.ValidationError("Choose a file or give a web address, not both.")
        if not (material or url or data.get("title")):
            raise forms.ValidationError("Choose a file, give a web address, or type a title.")
        if (material or url) and not data.get("rights"):
            self.add_error("rights", "Tick the box to confirm your right to use the material.")
        return data


class NeedsForm(forms.Form):
    """Empty follows the course."""

    conceptual = forms.IntegerField(required=False, min_value=0, max_value=5)
    numerical = forms.IntegerField(required=False, min_value=0, max_value=5)


class PublishForm(forms.Form):
    agree = forms.BooleanField(error_messages={"required": "Tick the box to publish."})

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["agree"].label = course.publish_wording


class ObjectiveForm(forms.ModelForm):
    # Not stripped as a whole, so the indentation of a first line of code survives.
    notes = forms.CharField(
        strip=False, max_length=20_000, widget=forms.Textarea(attrs={"rows": 14, "spellcheck": "true"}),
        help_text="Put code between lines of three backticks. " + MATHS_HELP, validators=[maths],
    )

    class Meta:
        model = Objective
        fields = ["text", "notes"]
        labels = {"text": "Learning objective"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def clean_text(self):
        maths(self.cleaned_data["text"])
        return self.cleaned_data["text"]

    def clean_notes(self):
        notes = self.cleaned_data["notes"].replace("\r\n", "\n").strip("\n")
        if not notes.strip():
            raise forms.ValidationError("Add some notes.")
        return notes
