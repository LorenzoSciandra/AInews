from django.urls import path

from . import views

app_name = "public"

urlpatterns = [
    path("", views.today, name="today"),
    path("anteprima/<int:revision>.jpg", views.social_preview, name="social_preview"),
    path("anteprima/<int:revision>-<slug:ratio>.jpg", views.social_preview, name="social_preview_ratio"),
    path("edizione/<str:day>/", views.edition, name="edition"),
    path("esplora/", views.explore, name="explore"),
    path("storia/<slug:slug>/", views.story_detail, name="story"),
    path("storia/<slug:slug>/revisioni/", views.story_history, name="story_history"),
    path("storia/<slug:slug>/confronto/", views.story_compare, name="story_compare"),
    path("s/<uuid:uid>/", views.story_by_uid, name="story_uid"),
    path("dossier/", views.dossier_list, name="dossier_list"),
    path("dossier/<slug:slug>/", views.dossier_detail, name="dossier"),
    path("domande/<slug:slug>/", views.question_detail, name="question"),
    path("impara/", views.learn, name="learn"),
    path("impara/percorsi/<slug:slug>/", views.learning_path, name="path"),
    path("salvati/", views.saved, name="saved"),
    path("preferenze/", views.preferences, name="preferences"),
    path("fonti/", views.sources_method, name="sources"),
    path("rettifiche/", views.corrections, name="corrections"),
    path("feed.xml", views.StoriesFeed(), name="feed"),
    path("frammenti/novita/", views.novelties_fragment, name="frag_novelties"),
    path("frammenti/storie/", views.stories_fragment, name="frag_stories"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("stato.json", views.status_json, name="status"),
]
