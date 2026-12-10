from django import forms
from django.conf import settings

from drafting.extraction import READERS


class UploadForm(forms.Form):
    material = forms.FileField(
        label="Teaching material (PDF, Word, PowerPoint, text or Markdown, up to 15 MB)",
        widget=forms.FileInput(attrs={"accept": ",".join(f".{kind}" for kind in READERS)}),
        error_messages={"required": "Choose a file."},
    )
    rights = forms.BooleanField(
        error_messages={"required": "Tick the box to confirm your right to use the material."},
    )

    whole_pdf = forms.BooleanField(
        required=False,
        label="This PDF has equations (sends the whole file, pictures included; 20 pages at most)",
    )

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rights"].label = course.rights_wording

    def clean_material(self):
        upload = self.cleaned_data["material"]
        self.kind = file_kind(upload)
        return upload


class _ManyFiles(forms.FileInput):
    allow_multiple_selected = True


class _ManyFilesField(forms.FileField):
    def clean(self, data, initial=None):
        one = super().clean
        if not data:
            return one(data, initial)
        return [one(item, initial) for item in data]


class ImportForm(forms.Form):
    files = _ManyFilesField(
        label="The files from the captions folder: index.csv and the .srt files (up to 15 MB in all)",
        widget=_ManyFiles(attrs={"accept": ".csv,.srt"}),
        error_messages={"required": "Choose the files."},
    )
    rights = forms.BooleanField(
        error_messages={"required": "Tick the box to confirm your right to use the material."},
    )
    publish = forms.BooleanField(
        required=False, initial=True,
        label="Publish each block as soon as it is drafted, and the course, so that its link works",
    )

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rights"].label = course.rights_wording


def file_kind(upload):
    kind = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if kind not in READERS:
        raise forms.ValidationError("That type of file cannot be read. Old .doc and .ppt files need saving as .docx or .pptx.")
    if upload.size > settings.UPLOAD_MAX_BYTES:
        raise forms.ValidationError("The file is larger than 15 MB.")
    return kind
