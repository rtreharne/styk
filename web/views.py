from django.conf import settings
from django.http import Http404, JsonResponse
from django.shortcuts import render


def home(request):
    sign_in_open = any("APPS" in p for p in settings.SOCIALACCOUNT_PROVIDERS.values())
    return render(request, "web/home.html", {"sign_in_open": sign_in_open})


def health(request):
    return JsonResponse({"status": "ok"})


def legal(request, page):
    if not (settings.OPERATOR_NAME and settings.CONTACT_EMAIL):
        raise Http404
    number = request.GET.get("course", "")
    return render(request, f"web/legal/{page}.html", {
        "operator_name": settings.OPERATOR_NAME,
        "contact_email": settings.CONTACT_EMAIL,
        "course_number": number if number.isdecimal() else "",
    })
