import csv
import io
from pathlib import Path

import pytest
from django.core.management import call_command

from routing.models import FuelStation


@pytest.fixture
def sample_csvs(tmp_path):
    fuel_csv = tmp_path / "fuel.csv"
    with fuel_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"])
        w.writerow([1, "Test Stop", "I-1 EXIT 1", "Springfield", "IL", 100, "3.259"])
        w.writerow([2, "Border Stop", "Hwy 1", "Winnipeg", "MB", 200, "1.10"])  # non-US, should be skipped
        w.writerow([3, "Ghost Town Stop", "Rte 9", "Nowheresville", "IL", 300, "2.999"])  # no coord match

    coords_csv = tmp_path / "coords.csv"
    with coords_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["city", "state", "lat", "lng"])
        w.writerow(["SPRINGFIELD", "IL", 39.7817, -89.6501])

    return fuel_csv, coords_csv


@pytest.mark.django_db
def test_load_fuel_stations_matches_and_skips_correctly(sample_csvs):
    fuel_csv, coords_csv = sample_csvs
    out = io.StringIO()
    call_command("load_fuel_stations", csv=str(fuel_csv), coords=str(coords_csv), stdout=out)

    assert FuelStation.objects.count() == 1
    station = FuelStation.objects.get()
    assert station.name == "Test Stop"
    assert station.latitude == pytest.approx(39.7817)
    assert station.longitude == pytest.approx(-89.6501)
    assert "Loaded 1" in out.getvalue()


@pytest.mark.django_db
def test_load_fuel_stations_clears_existing_by_default(sample_csvs):
    fuel_csv, coords_csv = sample_csvs
    FuelStation.objects.create(
        opis_id=999, name="Old", address="", city="X", state="XX",
        price_per_gallon="1.00", latitude=0, longitude=0,
    )
    call_command("load_fuel_stations", csv=str(fuel_csv), coords=str(coords_csv), stdout=io.StringIO())
    assert not FuelStation.objects.filter(opis_id=999).exists()


@pytest.mark.django_db
def test_load_fuel_stations_keep_existing_flag(sample_csvs):
    fuel_csv, coords_csv = sample_csvs
    FuelStation.objects.create(
        opis_id=999, name="Old", address="", city="X", state="XX",
        price_per_gallon="1.00", latitude=0, longitude=0,
    )
    call_command(
        "load_fuel_stations", csv=str(fuel_csv), coords=str(coords_csv),
        keep_existing=True, stdout=io.StringIO(),
    )
    assert FuelStation.objects.filter(opis_id=999).exists()
    assert FuelStation.objects.count() == 2
