from django.urls import path

from . import console

app_name = "console"

urlpatterns = [
    path("", console.queue, name="queue"),
    path("automazione/", console.automation_settings, name="automation"),
    path("accesso/", console.RateLimitedLoginView.as_view(), name="login"),
    path(
        "storia/<int:pk>/social/<int:revision>/<slug:lang>/", console.social_download, name="social_download"
    ),
    path("storia/<int:pk>/", console.story_console, name="story"),
    path("storia/<int:pk>/modifica/", console.edit_revision, name="edit"),
    path("storia/<int:pk>/anteprima/", console.preview, name="preview"),
    path("storia/<int:pk>/azione/<slug:name>/", console.action, name="action"),
    path("inserimento/", console.manual_insert, name="manual"),
    path("fonti/", console.sources_console, name="sources"),
    path("fonti/<slug:slug>/esegui/", console.run_source, name="run_source"),
    path("documenti/<int:pk>/riammetti/", console.readmit_document, name="readmit"),
    path("selezione/", console.selection_review, name="selection"),
    path("selezione/<int:pk>/giudizio/", console.selection_verdict, name="verdict"),
    path("metriche/", console.metrics, name="metrics"),
    path("valutazione/", console.blind_review, name="blind"),
    path("storia/<int:pk>/assistente/", console.assist, name="assist"),
    path("edizione/", console.edition, name="edition"),
    path("domande/", console.questions, name="questions"),
    path("domande/<int:pk>/", console.question_console, name="question"),
]
