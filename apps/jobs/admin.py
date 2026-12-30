from django.contrib import admin

from .models import Heartbeat, Job


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("kind", "idempotency_key", "state", "attempts", "run_after", "updated_at")
    list_filter = ("state", "kind")
    search_fields = ("idempotency_key",)


admin.site.register(Heartbeat)
