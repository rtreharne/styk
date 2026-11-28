from django import forms

from courses.models import LICENCE_NAME, Block, Course


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description"]
        labels = {"description": "Description (optional)"}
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
