from django import forms

from courses.models import LICENCE_NAME, Block, Course, Objective


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description", "half_life_days", "written_answers"]
        labels = {"description": "Description (optional)", "half_life_days": "Coverage half-life in days",
                  "written_answers": "Ask written-answer questions (each block can override this)"}
        help_texts = {
            "half_life_days": "How long until a right answer is worth half as much coverage. Leave empty to turn fading off.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class BlockForm(forms.ModelForm):
    class Meta:
        model = Block
        fields = ["title"]
        labels = {"title": "Block title"}


class PublishForm(forms.Form):
    agree = forms.BooleanField(
        label=f"I have the right to share this course, and I publish it under {LICENCE_NAME}",
        error_messages={"required": "Tick the box to publish."},
    )


class ObjectiveForm(forms.ModelForm):
    # Not stripped as a whole, so the indentation of a first line of code survives.
    notes = forms.CharField(
        strip=False, max_length=20_000, widget=forms.Textarea(attrs={"rows": 14, "spellcheck": "true"}),
        help_text="Put code between lines of three backticks.",
    )

    class Meta:
        model = Objective
        fields = ["text", "notes"]
        labels = {"text": "Learning objective"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def clean_notes(self):
        notes = self.cleaned_data["notes"].replace("\r\n", "\n").strip("\n")
        if not notes.strip():
            raise forms.ValidationError("Add some notes.")
        return notes
