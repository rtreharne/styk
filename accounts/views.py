from django.contrib import messages
from django.contrib.auth import get_user_model, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.forms import NameForm

PROVIDER_NAMES = {"google": "Google", "github": "GitHub"}


@login_required
@require_http_methods(["GET", "POST"])
def account(request):
    # A separate copy, so a rejected value never shows up as the current name.
    user = get_user_model().objects.get(pk=request.user.pk)
    form = NameForm(request.POST or None, instance=user)
    if form.is_valid():
        form.save()
        messages.success(request, "Name saved.")
        return redirect("account")
    providers = [
        PROVIDER_NAMES.get(a.provider, a.provider) for a in request.user.socialaccount_set.all()
    ]
    # So that records stay within reach after leaving a course.
    recorded = {r.course_id: r.course for r in request.user.records.select_related("course")}
    return render(request, "accounts/account.html", {
        "providers": providers, "form": form, "recorded": recorded.values(),
        "sprint_name": getattr(request.user, "sprint_name", None)})


@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request):
    if request.method == "POST":
        user = request.user
        logout(request)
        user.delete()
        messages.success(request, "Your account has been deleted.")
        return redirect("account_login")
    return render(request, "accounts/delete.html", {"course_count": request.user.courses.count()})
