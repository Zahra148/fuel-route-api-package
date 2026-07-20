"""
Loads the fuel price CSV into the database, resolving each station's
coordinates from a bundled offline city-centroid lookup table (no live
geocoding calls -- see routing/data/us_city_coordinates.csv and the model
docstring for why).

Usage:
    python manage.py load_fuel_stations
    python manage.py load_fuel_stations --csv path/to/other.csv --coords path/to/other_coords.csv
    python manage.py load_fuel_stations --keep-existing   # don't wipe the table first
"""
import csv
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from routing.models import FuelStation

DEFAULT_CSV = Path(__file__).resolve().parents[2] / "data" / "fuel-prices-for-be-assessment.csv"
DEFAULT_COORDS_CSV = Path(__file__).resolve().parents[2] / "data" / "us_city_coordinates.csv"


class Command(BaseCommand):
    help = "Load fuel station price data and match it to approximate coordinates."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=str(DEFAULT_CSV), help="Path to the fuel prices CSV.")
        parser.add_argument("--coords", default=str(DEFAULT_COORDS_CSV), help="Path to the city coordinates CSV.")
        parser.add_argument(
            "--keep-existing", action="store_true",
            help="Don't delete existing FuelStation rows before loading.",
        )
        parser.add_argument("--batch-size", type=int, default=1000)

    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        coords_path = Path(options["coords"])

        if not csv_path.exists():
            self.stderr.write(self.style.ERROR(f"Fuel price CSV not found: {csv_path}"))
            return
        if not coords_path.exists():
            self.stderr.write(self.style.ERROR(f"City coordinates CSV not found: {coords_path}"))
            return

        self.stdout.write(f"Loading city coordinate lookup from {coords_path} ...")
        coords_by_city_state = {}
        with coords_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = (row["city"].strip().upper(), row["state"].strip().upper())
                coords_by_city_state[key] = (float(row["lat"]), float(row["lng"]))
        self.stdout.write(f"  {len(coords_by_city_state):,} unique city/state coordinates available.")

        self.stdout.write(f"Reading fuel prices from {csv_path} ...")
        stations = []
        total_rows = 0
        skipped_no_match = 0
        skipped_bad_row = 0
        unmatched_examples = []

        with csv_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                total_rows += 1
                try:
                    city = row["City"].strip()
                    state = row["State"].strip()
                    price = float(row["Retail Price"])
                except (KeyError, ValueError):
                    skipped_bad_row += 1
                    continue

                key = (city.upper(), state.upper())
                coords = coords_by_city_state.get(key)
                if coords is None:
                    skipped_no_match += 1
                    if len(unmatched_examples) < 10:
                        unmatched_examples.append(f"{city}, {state}")
                    continue

                lat, lng = coords
                stations.append(FuelStation(
                    opis_id=int(row["OPIS Truckstop ID"]) if row.get("OPIS Truckstop ID") else 0,
                    name=row["Truckstop Name"].strip(),
                    address=row.get("Address", "").strip(),
                    city=city,
                    state=state,
                    rack_id=int(row["Rack ID"]) if row.get("Rack ID") else None,
                    price_per_gallon=price,
                    latitude=lat,
                    longitude=lng,
                ))

        with transaction.atomic():
            if not options["keep_existing"]:
                deleted, _ = FuelStation.objects.all().delete()
                self.stdout.write(f"Cleared {deleted:,} existing FuelStation rows.")
            FuelStation.objects.bulk_create(stations, batch_size=options["batch_size"])

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(stations):,} fuel stations "
            f"({total_rows:,} rows read, {skipped_no_match:,} skipped - no coordinate match, "
            f"{skipped_bad_row:,} skipped - malformed row)."
        ))
        if unmatched_examples:
            self.stdout.write(
                "  Examples of unmatched city/state (likely non-US or a naming mismatch): "
                + "; ".join(unmatched_examples)
            )
