from django.contrib import admin

from .models import Company, Level, Monitor, Position, Settings


class FixedRows(admin.ModelAdmin):
    """Rows the app creates itself: edit only."""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Settings)
class SettingsAdmin(FixedRows):
    def get_queryset(self, request):
        Settings.load()
        return super().get_queryset(request)


@admin.register(Monitor)
class MonitorAdmin(FixedRows):
    list_display = ["key", "has_monitor"]

    @admin.display(boolean=True, description="Uptime Kuma")
    def has_monitor(self, monitor):
        return bool(monitor.kuma_push_url)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["symbol", "name", "floor", "ceiling", "sticker_price", "buy_price", "is_active"]
    list_editable = ["floor", "ceiling", "sticker_price", "buy_price", "is_active"]


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ["__str__", "contracts", "credit", "opened_on", "closed_on", "alert"]
    list_filter = ["kind"]


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ["symbol", "floor", "ceiling"]
