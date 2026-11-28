from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

PROVIDER_NAMES = {"google": "Google", "github": "GitHub"}


@login_required
def account(request):
    providers = [
        PROVIDER_NAMES.get(a.provider, a.provider) for a in request.user.socialaccount_set.all()
    ]
    return render(request, "accounts/account.html", {"providers": providers})


@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request):
    if request.method == "POST":
        user = request.user
        logout(request)
        user.delete()
        messages.success(request, "Your account has been deleted.")
        return redirect("account_login")
    return render(request, "accounts/delete.html")
