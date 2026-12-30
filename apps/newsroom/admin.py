from django.contrib import admin

from .models import (
    AgentRun,
    ChangeLog,
    Claim,
    ClusterSuggestion,
    EditionDay,
    Entity,
    Evidence,
    Milestone,
    PublicationEvent,
    Question,
    QuestionVersion,
    Revision,
    SelectionAudit,
    ShortlistEntry,
    Story,
    StoryDocument,
    Topic,
    UpdateSignal,
)


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sensitive", "order")


class MilestoneInline(admin.TabularInline):
    model = Milestone
    extra = 1
    fk_name = "entity"


@admin.register(Entity)
class EntityAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "slug")
    search_fields = ("name", "synonyms")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [MilestoneInline]
    filter_horizontal = ("topics",)


class StoryDocumentInline(admin.TabularInline):
    model = StoryDocument
    fk_name = "story"
    extra = 0
    raw_id_fields = ("document", "derives_from")


@admin.register(Story)
class StoryAdmin(admin.ModelAdmin):
    list_display = (
        "working_title",
        "state",
        "collection",
        "score_total",
        "published_revision",
        "last_public_change_at",
    )
    list_filter = ("state", "collection", "topics")
    search_fields = ("working_title", "slug")
    filter_horizontal = ("topics", "entities")
    readonly_fields = (
        "uid",
        "published_revision",
        "score_total",
        "first_published_at",
        "last_public_change_at",
    )
    inlines = [StoryDocumentInline]


class EvidenceInline(admin.TabularInline):
    model = Evidence
    extra = 0
    raw_id_fields = ("document_version",)


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ("text", "kind", "revision")
    inlines = [EvidenceInline]
    raw_id_fields = ("revision",)


@admin.register(Revision)
class RevisionAdmin(admin.ModelAdmin):
    list_display = ("story", "number", "state", "kind", "published_at")
    list_filter = ("state", "kind")
    raw_id_fields = ("story", "previous")

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.state in Revision.IMMUTABLE_STATES:
            return False  # le versioni approvate sono immutabili
        return super().has_change_permission(request, obj)


for model in (ChangeLog, ClusterSuggestion, PublicationEvent, UpdateSignal):
    admin.site.register(model)


@admin.register(ShortlistEntry)
class ShortlistEntryAdmin(admin.ModelAdmin):
    list_display = ("day", "rank", "story", "kind", "score")
    list_filter = ("day", "kind")


@admin.register(SelectionAudit)
class SelectionAuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "document", "triage", "verdict", "readmitted", "reviewer")
    list_filter = ("triage", "verdict")
    raw_id_fields = ("document",)


class QuestionEvidenceInline(admin.TabularInline):
    from .models import QuestionEvidence

    model = QuestionEvidence
    extra = 1
    raw_id_fields = ["claim"]


@admin.register(QuestionVersion)
class QuestionVersionAdmin(admin.ModelAdmin):
    list_display = ["question", "number", "state", "verified_on", "published_at"]
    list_filter = ["state"]
    raw_id_fields = ["trigger_revision"]
    readonly_fields = ["state", "published_at", "approved_by"]
    inlines = [QuestionEvidenceInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["question", "published_version", "needs_review"]
    prepopulated_fields = {"slug": ["question"]}
    filter_horizontal = ["stories", "milestones", "topics"]
    readonly_fields = ["published_version", "needs_review"]


@admin.register(EditionDay)
class EditionDayAdmin(admin.ModelAdmin):
    list_display = ["day", "closed_at", "closed_by"]


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    """Registro in sola lettura: spiega che cosa hanno fatto gli agenti e non si riscrive."""

    list_display = ("created_at", "agent", "outcome", "story", "summary", "seconds", "engine")
    list_filter = ("agent", "outcome")
    search_fields = ("summary",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
