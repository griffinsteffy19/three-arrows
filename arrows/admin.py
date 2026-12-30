from django.contrib import admin

from .models import Ticker


@admin.register(Ticker)
class TickerAdmin(admin.ModelAdmin):
    list_display = ["symbol", "name", "position", "is_active", "has_monitor"]
    list_editable = ["position", "is_active"]

    @admin.display(boolean=True, description="Uptime Kuma")
    def has_monitor(self, ticker):
        return bool(ticker.kuma_push_url)
