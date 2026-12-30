from django.contrib import admin

from .models import LearningPath, PathStep, Resource


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "language", "level", "cost", "last_checked_at", "last_check_status")
    list_filter = ("kind", "language", "level", "cost")
    search_fields = ("title", "author")
    filter_horizontal = ("topics", "stories")
    prepopulated_fields = {"slug": ("title",)}


class StepInline(admin.TabularInline):
    model = PathStep
    extra = 1


@admin.register(LearningPath)
class PathAdmin(admin.ModelAdmin):
    inlines = [StepInline]
    filter_horizontal = ("topics",)
