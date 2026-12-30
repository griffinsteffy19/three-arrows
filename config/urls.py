from django.contrib import admin
from django.urls import path

from arrows import views
from trades import views as trades

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", views.healthz, name="healthz"),
    path("healthz/full/", views.healthz_full, name="healthz_full"),
    path("", trades.overview, name="overview"),
    path("arrows/", views.arrows, name="arrows"),
    path("status/", views.status, name="status"),
    path("trades/", trades.trades, name="trades"),
    path("trades/add/<str:kind>/", trades.add_position, name="add_position"),
    path("trades/<int:pk>/", trades.edit_position, name="edit_position"),
    path("trades/<int:pk>/close/", trades.close_position, name="close_position"),
    path("rules/", trades.rules_file, name="rules_file"),
    path("rules/download/", trades.download_rules, name="download_rules"),
    path("companies/", trades.companies, name="companies"),
    path("companies/add/", trades.edit_company, name="add_company"),
    path("companies/<int:pk>/", trades.edit_company, name="edit_company"),
    path("companies/<int:pk>/remove/", trades.remove_company, name="remove_company"),
    path("t/<str:symbol>/", views.ticker, name="ticker"),
    path("t/<str:symbol>/data.json", views.ticker_data, name="ticker_data"),
]
