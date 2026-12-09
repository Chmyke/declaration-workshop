from django.urls import path

from . import views

urlpatterns = [
    path("committee/", views.dashboard, name="committee_dashboard"),
    path("committee/amendments/<int:pk>/review/", views.open_review, name="committee_open_review"),
    path("committee/reviews/<int:pk>/", views.review, name="committee_review"),
    path("committee/reviews/<int:pk>/vote/", views.vote, name="committee_vote"),
    path("committee/reviews/<int:pk>/close/", views.close, name="committee_close"),
    path("committee/arbitrations/<int:pk>/", views.arbitration, name="committee_arbitration"),
    path(
        "committee/arbitrations/<int:pk>/vote/",
        views.arbitration_vote,
        name="committee_arbitration_vote",
    ),
    path(
        "committee/arbitrations/<int:pk>/close/",
        views.arbitration_close,
        name="committee_arbitration_close",
    ),
]
