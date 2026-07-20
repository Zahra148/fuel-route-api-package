from django.db import models


class FuelStation(models.Model):
    """
    A truck-stop / fuel station from the assessment's price dataset, enriched
    with approximate coordinates so it can be matched against a route.

    Coordinates are resolved from an offline city-centroid lookup at data-load
    time (see management/commands/load_fuel_stations.py) rather than by
    geocoding each of the ~8,000 rows individually against a live API -- that
    keeps data loading fast, free, deterministic, and (per the assessment's
    requirement to go easy on the map/routing API) makes zero external calls.
    """

    opis_id = models.IntegerField(db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=10, db_index=True)
    rack_id = models.IntegerField(null=True, blank=True)
    price_per_gallon = models.DecimalField(max_digits=7, decimal_places=4)

    latitude = models.FloatField(db_index=True)
    longitude = models.FloatField(db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["latitude", "longitude"]),
            models.Index(fields=["state"]),
        ]
        ordering = ["id"]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) - ${self.price_per_gallon}/gal"
