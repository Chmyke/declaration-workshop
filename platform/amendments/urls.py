from django.urls import path

from . import views

urlpatterns = [
    path("articles/<slug:key>/amendments/", views.article_amendments, name="article_amendments"),
    path("articles/<slug:key>/amendments/new/", views.propose, name="amendment_propose"),
    path("amendments/", views.amendment_list_all, name="amendment_list_all"),
    path("amendments/new/", views.propose, name="amendment_propose_new_article"),
    path("amendments/<int:pk>/", views.detail, name="amendment_detail"),
    path("amendments/<int:pk>/revise/", views.revise, name="amendment_revise"),
    path("amendments/<int:pk>/withdraw/", views.withdraw, name="amendment_withdraw"),
    path("amendments/<int:pk>/support/", views.support, name="amendment_support"),
]
