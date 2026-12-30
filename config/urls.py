from django.contrib import admin
from django.urls import path

from arrows import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", views.healthz, name="healthz"),
    path("healthz/full/", views.healthz_full, name="healthz_full"),
    path("", views.home, name="home"),
    path("status/", views.status, name="status"),
    path("t/<str:symbol>/", views.ticker, name="ticker"),
    path("t/<str:symbol>/data.json", views.ticker_data, name="ticker_data"),
]
