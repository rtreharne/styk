from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render


def home(request):
    sign_in_open = any("APPS" in p for p in settings.SOCIALACCOUNT_PROVIDERS.values())
    return render(request, "web/home.html", {"sign_in_open": sign_in_open})


@login_required
def dashboard(request):
    return render(request, "web/dashboard.html")


def health(request):
    return JsonResponse({"status": "ok"})
