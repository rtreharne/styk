from django.urls import path

from demo import views

urlpatterns = [
    path("", views.home, name="demo"),
    path("make/<int:course_pk>/", views.make, name="demo_make"),
    path("remove/<int:demo_pk>/", views.remove, name="demo_remove"),
]
