"""Put templates in the bank, each with filled-in versions ready to be asked."""

from django.utils import timezone

from practice.models import NumericalTemplate, Question
from practice.numerical import template as engine
from practice.numerical.formula import Bad

# Different numbers made from each template. Students share them.
VERSIONS = 8


def make_versions(item):
    """Returns False, and retires the template, if it no longer passes the checks."""
    try:
        made = engine.draw(item.data, VERSIONS)
    except Bad:
        retire(item)
        return False
    Question.objects.bulk_create(
        Question(
            objective_id=item.objective_id, template=item, kind=Question.Kind.NUM,
            stem=version["question"], explanation=version["solution"],
            numeric={
                "answer": version["answer"], "unit": item.data["answer_unit"],
                "mistakes": [{"value": m["value"], "why": m["why"]} for m in version["mistakes"]],
            },
        )
        for version in made
    )
    return True


def store(objective, datas):
    for data in datas:
        make_versions(NumericalTemplate.objects.create(objective=objective, data=data))


def without_versions(objective):
    """Templates written before students could be asked them."""
    return NumericalTemplate.objects.filter(objective=objective, retired_at=None, variants=None)


def retire(item, now=None):
    now = now or timezone.now()
    item.variants.filter(retired_at=None).update(retired_at=now)
    NumericalTemplate.objects.filter(pk=item.pk, retired_at=None).update(retired_at=now)
