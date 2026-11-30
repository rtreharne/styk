from django.urls import include, path
from django.views.generic import RedirectView

from accounts import views as account_views
from web import views

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    path("privacy/", views.legal, {"page": "privacy"}, name="privacy"),
    path("terms/", views.legal, {"page": "terms"}, name="terms"),
    path("report/", views.legal, {"page": "takedown"}, name="takedown"),
    path("", include("courses.urls")),
    path("", include("practice.urls")),
    path("", include("exams.urls")),
    path("demo/", include("demo.urls")),
    path("account/", account_views.account, name="account"),
    path("account/delete/", account_views.delete_account, name="account_delete"),
    # allauth's page for linking providers is not offered.
    path("accounts/3rdparty/", RedirectView.as_view(pattern_name="account")),
    path("accounts/", include("allauth.urls")),
]
