"""Put templates in the bank, each with filled-in versions ready to be asked."""

from django.db.models import Exists, OuterRef
from django.utils import timezone

from practice.models import NumericalTemplate, Question
from practice.numerical.formula import Bad
from practice.numerical.kinds import engine_for

# Different numbers made from each template. Students share them.
VERSIONS = 8


def make_versions(item):
    """Returns False, and retires the template, if it no longer passes the checks."""
    engine = engine_for(item.data)
    try:
        made = engine.draw(item.data, VERSIONS)
    except Bad:
        retire(item)
        return False
    Question.objects.bulk_create(
        Question(
            objective_id=item.objective_id, template=item,
            # A question with several right options is still a calculation: it fills the calculation's place.
            kind=Question.Kind.NUM,
            stem=version["question"], explanation=version["solution"], figure=version.get("figure"),
            options=engine.options_for(item.data, version),
        )
        for version in made
    )
    return True


def store(objective, datas):
    for data in datas:
        make_versions(NumericalTemplate.objects.create(objective=objective, data=data))


def without_versions(objective):
    """Templates written before students could be asked them."""
    live = Question.objects.filter(template=OuterRef("pk"), retired_at=None)
    return NumericalTemplate.objects.filter(~Exists(live), objective=objective, retired_at=None)


def retire(item, now=None):
    now = now or timezone.now()
    item.variants.filter(retired_at=None).update(retired_at=now)
    NumericalTemplate.objects.filter(pk=item.pk, retired_at=None).update(retired_at=now)
