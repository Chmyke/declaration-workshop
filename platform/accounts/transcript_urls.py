from django.urls import path

from . import views

urlpatterns = [
    path("account/", views.profile, name="profile"),
    path("transcripts/new/", views.transcript_new, name="transcript_new"),
    path("transcripts/<int:pk>/", views.transcript_detail, name="transcript_detail"),
]
