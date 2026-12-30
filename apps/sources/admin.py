from django.contrib import admin

from .models import Document, DocumentVersion, FetchRun, Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "status",
        "terms_status",
        "cadence_minutes",
        "auto_publish",
        "last_success_at",
        "consecutive_failures",
    )
    list_filter = ("status", "terms_status", "role", "kind", "auto_publish")
    search_fields = ("name", "slug", "publisher")
    readonly_fields = (
        "last_attempt_at",
        "last_success_at",
        "next_due_at",
        "consecutive_failures",
        "failing_since",
        "last_error",
        "last_http_status",
        "etag",
        "last_modified",
        "cursor",
        "last_item_count",
        "zero_streak",
        "retry_after_until",
        "fetch_lock_until",
    )
    filter_horizontal = ("default_topics",)


@admin.register(FetchRun)
class FetchRunAdmin(admin.ModelAdmin):
    list_display = (
        "source",
        "started_at",
        "trigger",
        "outcome",
        "http_status",
        "items_found",
        "items_new",
        "candidates_created",
    )
    list_filter = ("outcome", "source", "trigger")
    readonly_fields = [f.name for f in FetchRun._meta.fields]


class VersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    fields = ("number", "version_label", "title", "fetched_at", "content_hash")
    readonly_fields = fields
    can_delete = False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "source", "triage", "published_at", "first_seen_at")
    list_filter = ("triage", "source", "kind")
    search_fields = ("title", "external_id", "canonical_url")
    inlines = [VersionInline]
    readonly_fields = (
        "current_version",
        "first_seen_at",
        "last_seen_at",
        "prescore",
        "identifiers",
        "outbound_links",
    )
