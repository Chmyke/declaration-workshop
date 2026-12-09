from django.urls import path

from . import views

urlpatterns = [
    path("", views.text, name="home"),
    path("articles/<slug:key>/", views.article, name="article"),
    path("articles/<slug:key>/diff/<int:a>/<int:b>/", views.diff, name="article_diff"),
]
