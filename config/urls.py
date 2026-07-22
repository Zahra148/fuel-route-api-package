from django.contrib import admin
from django.urls import include, path

from routing.views import map_view

from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(url="/map/", permanent=False)),
    path("admin/", admin.site.urls),
    path("api/", include("routing.urls")),
    path("map/", map_view, name="map"),  # bonus visual demo, not part of the required API
]