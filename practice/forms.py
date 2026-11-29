from django import forms

from courses.validators import MATHS_HELP, maths, maths_lines
from practice import checks


class QuestionForm(forms.Form):
    stem = forms.CharField(
        label="Question", max_length=6_000, strip=False, widget=forms.Textarea(attrs={"rows": 8}),
        help_text="Put code between lines of three backticks. " + MATHS_HELP, validators=[maths],
    )
    explanation = forms.CharField(required=False, max_length=4_000, widget=forms.Textarea(attrs={"rows": 3}),
                                  validators=[maths])

    def __init__(self, *args, question, **kwargs):
        self.kind = question.kind
        initial = {"stem": question.stem, "explanation": question.explanation}
        for i, option in enumerate(question.options):
            initial[f"text_{i}"], initial[f"correct_{i}"] = option["text"], option["correct"]
        super().__init__(*args, initial=initial, **kwargs)
        self.count = len(question.options)
        for i in range(self.count):
            self.fields[f"text_{i}"] = forms.CharField(label=f"Option {i + 1}", max_length=checks.MAX_OPTION_CHARS,
                                                     validators=[maths])
            self.fields[f"correct_{i}"] = forms.BooleanField(label=f"Option {i + 1} is correct", required=False)

    def option_fields(self):
        return [(self[f"text_{i}"], self[f"correct_{i}"]) for i in range(self.count)]

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        data["stem"] = data["stem"].replace("\r\n", "\n").strip("\n")
        data["options"] = [{"text": data[f"text_{i}"], "correct": data[f"correct_{i}"]} for i in range(self.count)]
        if problem := checks.structure_problem(self.kind, data["stem"], data["options"]):
            raise forms.ValidationError(problem)
        return data


def _lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


class WrittenQuestionForm(forms.Form):
    stem = forms.CharField(
        label="Question", max_length=6_000, strip=False, widget=forms.Textarea(attrs={"rows": 8}),
        help_text="Put code between lines of three backticks. " + MATHS_HELP, validators=[maths],
    )
    model_answer = forms.CharField(max_length=2_000, widget=forms.Textarea(attrs={"rows": 3}), validators=[maths])
    core = forms.CharField(
        label="Ideas an answer must contain, one per line", max_length=1_500,
        widget=forms.Textarea(attrs={"rows": 3}), help_text="All of these are needed. Keep them to the minimum.",
        validators=[maths_lines],
    )
    supporting = forms.CharField(label="Ideas that are a bonus, one per line", required=False, max_length=1_500,
                                 widget=forms.Textarea(attrs={"rows": 3}), validators=[maths_lines])
    misconceptions = forms.CharField(label="Mistakes that rule an answer out, one per line", required=False,
                                     max_length=1_500, widget=forms.Textarea(attrs={"rows": 3}),
                                     validators=[maths_lines])

    def __init__(self, *args, question, **kwargs):
        rubric = question.rubric
        initial = {"stem": question.stem, "model_answer": rubric["model_answer"]}
        for name in ("core", "supporting", "misconceptions"):
            initial[name] = "\n".join(rubric.get(name, []))
        super().__init__(*args, initial=initial, **kwargs)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        data["stem"] = data["stem"].replace("\r\n", "\n").strip("\n")
        data["rubric"] = {name: _lines(data[name]) for name in ("core", "supporting", "misconceptions")}
        data["rubric"]["model_answer"] = data["model_answer"]
        if not data["rubric"]["core"]:
            raise forms.ValidationError("Give at least one essential idea.")
        data["options"], data["explanation"] = [], ""
        return data
