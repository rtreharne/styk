from django import forms
from django.conf import settings

from courses.models import LICENCE_NAME
from drafting.extraction import READERS


class UploadForm(forms.Form):
    material = forms.FileField(
        label="Teaching material (PDF, Word, PowerPoint, text or Markdown, up to 15 MB)",
        widget=forms.FileInput(attrs={"accept": ",".join(f".{kind}" for kind in READERS)}),
        error_messages={"required": "Choose a file."},
    )
    rights = forms.BooleanField(
        label=f"I have the right to use this material and to share what is made from it openly under {LICENCE_NAME}",
        error_messages={"required": "Tick the box to confirm your right to use the material."},
    )

    whole_pdf = forms.BooleanField(
        required=False,
        label="PDF with equations: send the whole file, pictures included, so that they are read correctly "
              "(20 pages at most)",
    )

    def clean_material(self):
        upload = self.cleaned_data["material"]
        self.kind = file_kind(upload)
        return upload


def file_kind(upload):
    kind = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if kind not in READERS:
        raise forms.ValidationError("That type of file cannot be read. Old .doc and .ppt files need saving as .docx or .pptx.")
    if upload.size > settings.UPLOAD_MAX_BYTES:
        raise forms.ValidationError("The file is larger than 15 MB.")
    return kind
