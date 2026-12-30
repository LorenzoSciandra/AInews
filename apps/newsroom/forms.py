from django import forms
from django.forms import inlineformset_factory

from apps.library.models import Resource
from apps.sources.models import DocumentVersion, Source

from .interest import LABELS
from .models import EVIDENCE_STATES, FORMATS, GEOS, SECTORS, Claim, Entity, Evidence, Revision, Story, Topic

SCORE_CHOICES = [(i, str(i)) for i in range(5)]


class RevisionForm(forms.ModelForm):
    next_step_url = forms.URLField(
        label="Link del passo successivo", max_length=600, required=False, assume_scheme="https"
    )

    class Meta:
        model = Revision
        fields = [
            "kind",
            "title",
            "short_title",
            "dek",
            "what_changed",
            "why_it_matters",
            "uncertain",
            "in_breve",
            "capire",
            "tecnico",
            "next_step_text",
            "next_step_url",
            "change_summary",
            "correction_note",
            "chart_key",
            "explainer",
            "reader_question",
            "short_answer",
            "main_limit",
            "importance",
            "event_date",
            "announce",
        ]
        widgets = {
            "what_changed": forms.Textarea(attrs={"rows": 2}),
            "why_it_matters": forms.Textarea(attrs={"rows": 2}),
            "uncertain": forms.Textarea(attrs={"rows": 2}),
            "in_breve": forms.Textarea(attrs={"rows": 4}),
            "capire": forms.Textarea(attrs={"rows": 8}),
            "tecnico": forms.Textarea(attrs={"rows": 8}),
            "correction_note": forms.Textarea(attrs={"rows": 2}),
            "explainer": forms.Textarea(attrs={"rows": 8, "spellcheck": "false", "class": "mono"}),
            "event_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.public.charts import CHARTS

        self.fields["chart_key"] = forms.ChoiceField(
            label="Grafica",
            required=False,
            choices=[("", "Nessuna")] + [(k, v["label"]) for k, v in CHARTS.items()],
        )


class StoryMetaForm(forms.ModelForm):
    """Metadati della storia. Salvare non tocca la storia pubblica: i valori vanno nella bozza aperta."""

    def save(self, commit=True, user=None):
        from .services import stage_story_meta

        stage_story_meta(self.instance, self.cleaned_data, user=user)
        return self.instance

    class Meta:
        model = Story
        fields = [
            "format",
            "evidence_status",
            "sector",
            "geo",
            "topics",
            "entities",
            "has_code",
            "has_weights",
            "event_date",
        ]
        widgets = {
            "topics": forms.CheckboxSelectMultiple,
            "entities": forms.SelectMultiple(attrs={"size": 6}),
            "event_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class InterestForm(forms.Form):
    """Quanto la storia riguarda chi non sviluppa software: decide posizione e durata in prima pagina."""

    interest = forms.TypedChoiceField(
        label="Interesse per chi legge",
        choices=[(k, f"{k} · {v}") for k, v in LABELS.items()],
        coerce=int,
    )
    interest_why = forms.CharField(label="Perché", max_length=300)


class ScoreForm(forms.Form):
    novelty = forms.TypedChoiceField(label="Novità (30%)", choices=SCORE_CHOICES, coerce=int)
    novelty_why = forms.CharField(label="Perché", max_length=400)
    solidity = forms.TypedChoiceField(label="Solidità (30%)", choices=SCORE_CHOICES, coerce=int)
    solidity_why = forms.CharField(label="Perché", max_length=400)
    impact = forms.TypedChoiceField(label="Impatto (25%)", choices=SCORE_CHOICES, coerce=int)
    impact_why = forms.CharField(label="Perché", max_length=400)
    utility = forms.TypedChoiceField(label="Utilità (15%)", choices=SCORE_CHOICES, coerce=int)
    utility_why = forms.CharField(label="Perché", max_length=400)
    niche_exception = forms.CharField(
        label="Eccezione motivata per tema di nicchia", max_length=300, required=False
    )


class EvidenceChoice(forms.ModelMultipleChoiceField):
    def label_from_instance(self, ev):
        doc = ev.document_version.document
        where = f" · {ev.locator}" if ev.locator else ""
        return f"{ev.get_role_display()}, {ev.get_stance_display().lower()}: {doc.title[:70]} ({doc.source.name}){where}"


class ClaimForm(forms.ModelForm):
    """Un'affermazione con tutte le sue evidenze: si vedono tutte, se ne aggiunge o aggiorna una per volta."""

    remove_evidence = EvidenceChoice(
        queryset=Evidence.objects.none(),
        label="Evidenze collegate (spunta per rimuovere)",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    document_version = forms.ModelChoiceField(
        queryset=DocumentVersion.objects.none(),
        label="Aggiungi o aggiorna un'evidenza (versione del documento)",
        required=False,
    )
    locator = forms.CharField(label="Punto preciso", max_length=200, required=False)
    evidence_role = forms.ChoiceField(
        label="Ruolo della fonte", choices=[("", "Fonte primaria"), *Evidence.ROLES], required=False
    )
    evidence_stance = forms.ChoiceField(
        label="Posizione",
        choices=[("", "Secondo il ruolo"), *Evidence.STANCES],
        required=False,
        help_text="Una contestazione contesta; le altre fonti supportano o chiariscono.",
    )

    class Meta:
        model = Claim
        fields = ["order", "text", "kind", "value", "unit", "protocol"]
        widgets = {
            "text": forms.Textarea(attrs={"rows": 2}),
            "order": forms.NumberInput(attrs={"class": "narrow"}),
        }

    def __init__(self, *args, versions=None, **kwargs):
        super().__init__(*args, **kwargs)
        if versions is not None:
            self.fields["document_version"].queryset = versions
        if self.instance.pk:
            self.fields["remove_evidence"].queryset = self.instance.evidence.select_related(
                "document_version__document__source"
            ).order_by("pk")

    def clean(self):
        cd = super().clean()
        role = cd.get("evidence_role") or "primaria"
        stance = cd.get("evidence_stance") or ("contesta" if role == "contestazione" else "supporta")
        if cd.get("document_version") and (role == "contestazione") != (stance == "contesta"):
            self.add_error(
                "evidence_stance",
                "Ruolo e posizione non sono coerenti: una contestazione contesta, le altre fonti no.",
            )
        cd["evidence_role"], cd["evidence_stance"] = role, stance
        return cd


ClaimFormSet = inlineformset_factory(Revision, Claim, form=ClaimForm, extra=1, can_delete=True)


class ManualDocumentForm(forms.Form):
    source = forms.ModelChoiceField(
        label="Canale di provenienza",
        required=False,
        empty_label="Altra fonte manuale",
        queryset=Source.objects.filter(kind="manuale", status="manuale").exclude(slug="manuale"),
        help_text="Per le segnalazioni social scegli il canale e inserisci il link diretto. Verifica separatamente le affermazioni.",
    )
    title = forms.CharField(label="Titolo del documento", max_length=500)
    url = forms.URLField(label="Link diretto alla fonte", max_length=600, assume_scheme="https")
    publisher = forms.CharField(label="Editore o ente", max_length=200)
    published_on = forms.DateField(
        label="Data di pubblicazione della fonte",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="Lascia vuoto se ignota",
    )
    kind = forms.ChoiceField(
        label="Tipo",
        choices=[
            ("post", "Annuncio o articolo"),
            ("paper", "Paper"),
            ("release", "Release"),
            ("atto", "Atto ufficiale"),
            ("dato", "Dato statistico"),
            ("studio", "Studio o rapporto"),
        ],
    )
    summary = forms.CharField(
        label="Note e breve estratto (entro i diritti)",
        widget=forms.Textarea(attrs={"rows": 4}),
        required=False,
    )
    checked_on = forms.DateField(label="Controllato il", widget=forms.DateInput(attrs={"type": "date"}))


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Motivo", max_length=1000, widget=forms.Textarea(attrs={"rows": 2}))


class SnoozeForm(forms.Form):
    until = forms.DateField(label="Rinvia fino al", widget=forms.DateInput(attrs={"type": "date"}))
    reason = forms.CharField(label="Motivo", max_length=300, required=False)


class MergeForm(forms.Form):
    target = forms.ModelChoiceField(queryset=Story.objects.none(), label="Unisci questa storia in")
    reason = forms.CharField(label="Motivo", max_length=300, required=False)

    def __init__(self, *args, story=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Story.objects.exclude(state__in=["scartata", "unita"])
        if story is not None:
            qs = qs.exclude(pk=story.pk)
        self.fields["target"].queryset = qs.order_by("-created_at")


class QueueFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Cerca")
    stato = forms.ChoiceField(
        required=False, label="Stato", choices=[("", "Da lavorare")] + list(Story.State.choices)
    )
    banda = forms.ChoiceField(
        required=False,
        label="Collocazione proposta",
        choices=[
            ("", "Tutte"),
            ("evidenza", "In evidenza"),
            ("tematico", "Flusso tematico"),
            ("candidato", "Candidato"),
            ("verifica", "Da verificare"),
        ],
    )
    tema = forms.ModelChoiceField(
        required=False, queryset=Topic.objects.all(), label="Tema", to_field_name="slug"
    )
    fonte = forms.CharField(required=False, label="Fonte (slug)")
    rinviate = forms.BooleanField(required=False, label="Mostra rinviate")


__all__ = [
    "EVIDENCE_STATES",
    "FORMATS",
    "GEOS",
    "SECTORS",
    "Entity",
    "Resource",
]
