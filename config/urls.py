from django.contrib import admin
from django.urls import include, path

from routing.views import map_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("routing.urls")),
    path("map/", map_view, name="map"),  # bonus visual demo, not part of the required API
]
