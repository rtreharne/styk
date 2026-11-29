from django import forms

from courses.models import LICENCE_NAME, Block, Course, Objective
from courses.validators import MATHS_HELP, maths


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description", "half_life_days", "written_answers", "written_every", "numerical_share"]
        labels = {"description": "Description (optional)", "half_life_days": "Coverage half-life in days",
                  "written_answers": "Ask written-answer questions (each block can override this)",
                  "written_every": "How often to ask a written-answer question",
                  "numerical_share": "Calculation questions, as a percentage"}
        help_texts = {
            "half_life_days": "How long until a right answer is worth half as much coverage. Leave empty to turn fading off.",
            "written_every": "At most this often, and never two in a row. It applies where written answers are on.",
            "numerical_share": ("Of the questions that are not written answers, from 0 to 100. STYK writes and checks "
                                "them as students practise, for objectives that can be calculated. The checks can "
                                "miss mistakes. Each block can override this."),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["written_every"].required = False
        self.fields["numerical_share"].required = False

    def clean_numerical_share(self):
        share = self.cleaned_data["numerical_share"]
        return self.instance.numerical_share if share is None else share

    def clean_written_every(self):
        return self.cleaned_data["written_every"] or self.instance.written_every


class BlockForm(forms.ModelForm):
    class Meta:
        model = Block
        fields = ["title"]
        labels = {"title": "Block title"}


class ShareForm(forms.Form):
    share = forms.IntegerField(required=False, min_value=0, max_value=100)


class PublishForm(forms.Form):
    agree = forms.BooleanField(
        label=f"I have the right to share this course, and I publish it under {LICENCE_NAME}",
        error_messages={"required": "Tick the box to publish."},
    )


_NUMERICAL = [("", "Let STYK decide"), ("true", "Yes"), ("false", "No")]


class ObjectiveForm(forms.ModelForm):
    # Not stripped as a whole, so the indentation of a first line of code survives.
    notes = forms.CharField(
        strip=False, max_length=20_000, widget=forms.Textarea(attrs={"rows": 14, "spellcheck": "true"}),
        help_text="Put code between lines of three backticks. " + MATHS_HELP, validators=[maths],
    )

    numerical = forms.TypedChoiceField(
        label="Examine with calculations", required=False, choices=_NUMERICAL, empty_value=None,
        coerce=lambda value: value == "true",
        help_text="Applies where the course or block has a share of calculation questions.",
    )

    class Meta:
        model = Objective
        fields = ["text", "notes", "numerical"]
        labels = {"text": "Learning objective"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["numerical"] = {True: "true", False: "false", None: ""}[self.instance.numerical]

    def clean_text(self):
        maths(self.cleaned_data["text"])
        return self.cleaned_data["text"]

    def clean_notes(self):
        notes = self.cleaned_data["notes"].replace("\r\n", "\n").strip("\n")
        if not notes.strip():
            raise forms.ValidationError("Add some notes.")
        return notes
