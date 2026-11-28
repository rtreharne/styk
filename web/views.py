from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render


def home(request):
    sign_in_open = any("APPS" in p for p in settings.SOCIALACCOUNT_PROVIDERS.values())
    return render(request, "web/home.html", {"sign_in_open": sign_in_open})


def health(request):
    return JsonResponse({"status": "ok"})
