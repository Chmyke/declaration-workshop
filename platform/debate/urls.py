from django.urls import path

from . import views

urlpatterns = [
    path("amendments/<int:pk>/arguments/new/", views.post_argument, name="argument_post"),
    path(
        "argument-revisions/<int:pk>/reformulate/",
        views.reformulate_argument,
        name="reformulate_argument",
    ),
    path(
        "amendment-revisions/<int:pk>/reformulate/",
        views.reformulate_rationale,
        name="reformulate_rationale",
    ),
    path("reformulations/<int:pk>/decide/", views.decide, name="reformulation_decide"),
]
