from django import forms

from exams.models import MOST_QUESTIONS


class ExamForm(forms.Form):
    title = forms.CharField(label="Title of the exam", max_length=100)
    blocks = forms.MultipleChoiceField(
        label="Blocks to examine", widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Choose at least one block."},
    )
    number = forms.IntegerField(label="Number of questions", min_value=1, max_value=MOST_QUESTIONS, initial=20)

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        usable = course.blocks.filter(objectives__isnull=False).distinct().order_by("position", "pk")
        self.fields["blocks"].choices = [(str(b.pk), b.title) for b in usable]


class CheckedForm(forms.Form):
    checked = forms.BooleanField(
        label="I have checked every question and its marked answer, and I am responsible for this paper",
        error_messages={"required": "Tick the box once you have checked every question."},
    )
