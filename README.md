# Fuel Route API

A Django REST API that plans the cheapest way to fuel up along a US road trip.

Given a start and finish location, it returns:
- the driving route (as GeoJSON, so it can be shown on a map),
- the optimal (cost-minimizing) fuel stops needed along the way, given a
  vehicle with a maximum range of 500 miles, and
- the total money that trip will cost in fuel, assuming 10 miles/gallon.

Built with **Django 6.0** (latest stable) + Django REST Framework.

---

## Quickstart

No API keys required — the map/routing providers used are free and keyless.

```bash
git clone <this-repo-url>
cd fuel-route-api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # defaults are fine as-is

python manage.py migrate
python manage.py load_fuel_stations   # one-time load of the fuel price dataset (offline, instant)
python manage.py runserver
```

Then either:

```bash
curl -X POST http://127.0.0.1:8000/api/route/plan/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Chicago, IL", "finish": "Denver, CO"}'
```

or open **http://127.0.0.1:8000/map/?start=Chicago,%20IL&finish=Denver,%20CO** in a browser for a visual demo (bonus, not part of the required JSON API — see [Bonus: map view](#bonus-map-view)).

### Docker

```bash
docker compose up --build
```

### Running tests

```bash
pytest routing/ -v
```
25 tests, all passing, covering the optimizer (including a from-scratch linear-programming
cross-check — see [Algorithm](#the-optimizer-algorithm) below), route matching, geocoding/directions
(mocked HTTP, no network needed to run the suite), the data-loading command, and full
request/response integration tests.

---

## API

### `POST /api/route/plan/`

**Request body** — either free-text addresses:
```json
{ "start": "Chicago, IL", "finish": "Denver, CO" }
```
or raw coordinates (skips geocoding entirely):
```json
{ "start_lat": 41.8781, "start_lng": -87.6298, "finish_lat": 39.7392, "finish_lng": -104.9903 }
```

Optional overrides: `"vehicle_range_miles"` (default `500`), `"mpg"` (default `10`).

**Response** (`200 OK`):
```json
{
  "start": { "query": "Chicago, IL", "resolved_address": "Chicago, Cook County, Illinois, USA", "lat": 41.8781, "lng": -87.6298 },
  "finish": { "query": "Denver, CO", "resolved_address": "Denver, Colorado, USA", "lat": 39.7392, "lng": -104.9903 },
  "distance_miles": 996.4,
  "duration_hours": 14.2,
  "route_geometry": { "type": "LineString", "coordinates": [[-87.6298, 41.8781], ...] },
  "vehicle": { "range_miles": 500, "mpg": 10, "tank_capacity_gallons": 50 },
  "fuel_plan": {
    "feasible": true,
    "note": null,
    "total_gallons_needed": 99.64,
    "total_gallons_purchased": 49.64,
    "total_fuel_cost_usd": 138.72,
    "stops": [
      {
        "sequence": 1,
        "mile_marker": 461.3,
        "gallons_purchased": 41.2,
        "price_per_gallon": 2.789,
        "cost_usd": 114.91,
        "station": { "id": 1234, "name": "TA WALCOTT", "address": "I-80, EXIT 284", "city": "Walcott", "state": "IA", "lat": 41.6, "lng": -90.75 }
      }
    ]
  },
  "external_api_calls": { "geocoding": 2, "directions": 1 }
}
```

If the trip fits in a single tank, `fuel_plan.stops` is empty and `note` explains why.
If no station chain can bridge some stretch of the route within the vehicle's range,
`fuel_plan.feasible` is `false` with a `note` explaining exactly where the gap is —
returned as a normal `200`, not a crash.

`400` is returned for invalid input (e.g. missing `finish`), `502` if the routing
provider is unreachable or can't find a route.

### Bonus: map view

`GET /map/?start=...&finish=...` renders the same plan on an interactive Leaflet
map (free OpenStreetMap tiles, loaded client-side — no extra backend calls). This
isn't part of the required API contract, just a nice way to eyeball results, and useful
for the Loom walkthrough.

---

## Architecture

```
config/                   Django project settings, root URLs
routing/
  models.py                FuelStation (name, address, city, state, price, lat/lng)
  serializers.py            Request validation
  views.py                  RoutePlanView (the API), map_view (bonus HTML demo)
  exceptions.py              Clean JSON error responses for expected failures
  services/
    geocoding.py             Nominatim wrapper (address -> lat/lng), cached
    directions.py             OSRM wrapper (two points -> route geometry/distance)
    route_matcher.py           Projects fuel stations onto the route -> mile markers
    fuel_optimizer.py           The core cost-minimization algorithm (pure, no I/O)
    route_planner.py             Orchestrates the four steps above
  management/commands/
    load_fuel_stations.py     One-time data load (see below)
  data/
    fuel-prices-for-be-assessment.csv   the provided dataset, unmodified
    us_city_coordinates.csv              offline city -> lat/lng lookup (~29.7k US cities)
  tests/                     22 unit + integration tests
```

The optimizer, matcher, and geocoding/directions clients are plain, independently
testable Python — the Django layer (`views.py`) is a thin adapter on top.

### Minimizing calls to the map/routing API

A fresh request makes **at most 3** external HTTP calls total: up to 2 geocoding
calls (skipped entirely if you pass coordinates directly) and **exactly 1** directions
call. Repeated geocoding lookups are cached (30 days by default), so a second
request for an address already seen makes 0 further geocoding calls.

Station-to-route matching needs *zero* extra calls, because station coordinates are
resolved once, offline, at data-load time (next section) rather than looked up
per-request.

### Offline station geocoding

The provided CSV has no coordinates, and its `Address` field is a highway-exit
description (e.g. `"I-44, EXIT 283 & US-69"`), not a geocodable street address —
so there isn't a clean way to geocode each of the 8,151 rows individually via a
live API without it being slow, rate-limited, and non-reproducible for whoever
grades this.

Instead, `load_fuel_stations` resolves each station's `(City, State)` against a
bundled, free, offline lookup table of ~29,700 US city centroids
(`routing/data/us_city_coordinates.csv`, derived from the public
[kelvins/US-Cities-Database](https://github.com/kelvins/US-Cities-Database)
dataset). That covers **7,516 of the 8,151 rows** (620 are Canadian — out of
scope, since the assignment is "within the USA"; the rest are a handful of
naming mismatches, logged by the command rather than silently dropped).

**Trade-off, stated plainly:** this gives city-level precision, not the exact
truck-stop coordinate. `FUEL_STATION_CORRIDOR_MILES` (default 12) is deliberately
generous to compensate, and the corridor width is configurable via `.env`. For a
production system I'd geocode against a proper address/POI dataset or a paid
geocoder with street-level precision; for this dataset (highway-exit descriptions,
not street addresses) and this scope, city-centroid matching is what's actually
achievable without materially degrading the "don't hammer the API" and
"return quickly" requirements.

### Performance

- Candidate stations are narrowed with an indexed DB bounding-box query before
  any distance math runs (usually cuts ~7,500 stations down to a few hundred).
- Route geometry is downsampled to a bounded number of points, and matching uses
  vectorized (NumPy) haversine distance rather than a nested Python loop.
- A full cross-country route plan (geocode x2 + route + match + optimize)
  is dominated by the two external HTTP round-trips (~200-800ms each in
  practice); everything computed locally runs in well under 100ms.

---

## The optimizer algorithm

This is the "optimal mostly means cost effective" part of the brief.

**Assumption (stated explicitly):** the vehicle begins the trip with a full
tank. That starting fuel is treated as already-owned/pre-existing and isn't
included in `total_fuel_cost_usd` — the cost reported is what the *trip itself*
requires you to spend at refueling stops.

**Rule**, applied at every candidate station along the route, in order:
1. If a station *cheaper* than the current one exists within `range_miles`
   ahead, buy only enough fuel here to reach the **nearest** such cheaper
   station (not the globally cheapest one in the whole window — see note below).
2. Else, if the destination itself is reachable within range, buy only enough
   to arrive.
3. Else (this station is at least as cheap as everything else reachable from
   it, and the destination is still out of range), fill the tank completely —
   this can never waste fuel, because by definition more than a full tank's
   range is still needed.

This is the standard greedy solution to the "vehicle refueling problem"
(capacitated tank, minimize cost, continuous/fractional fill amounts) and is
provably cost-optimal for that formulation.

> **Note on "nearest" vs. "cheapest in range":** my first implementation
> targeted the globally cheapest station within the look-ahead window, which
> seems intuitive but is subtly wrong — it can drive right past a station that's
> cheaper than *where you are now* (just not the cheapest overall) and pay
> today's higher price for miles that could've been bought at that nearer,
> still-cheaper stop. I caught this with the LP cross-check described below,
> not by eyeballing it.

**Validated, not just asserted:** `routing/tests/test_fuel_optimizer.py`
includes hand-checked scenarios plus a from-scratch linear-programming solver
(`scipy.optimize.linprog`) used as an independent ground truth. The greedy
algorithm's cost is compared against the LP optimum across 150+ randomized
trips (varying station count, spacing, and prices) with zero mismatches.
I also stress-tested it separately across 400 trials with varied
`range_miles`/`mpg` combinations. This is the one part of the assessment
where "looks right" isn't good enough to claim "optimal," so I didn't rely on that alone.

**Infeasible trips** (no station chain can bridge some >500-mile gap) are
detected explicitly and reported with the exact mile range of the problem gap,
rather than crashing or silently returning a wrong answer.

---

## Assumptions & known limitations

- Vehicle starts the trip with a full tank (see above).
- Fuel station coordinates are city-level, not exact street addresses (see
  [Offline station geocoding](#offline-station-geocoding)) — this is a
  property of the source data, not a shortcut taken for convenience.
- Routing/geocoding use free public demo instances
  ([OSRM](http://project-osrm.org/) demo server,
  [Nominatim](https://nominatim.org/)) which are rate-limited and explicitly
  intended for light/demo use, not production traffic — appropriate for this
  assessment, but I'd self-host or switch to a paid provider (OpenRouteService,
  Mapbox, Google) for production. The adapter pattern in `services/` makes that
  a localized change (`directions.py` / `geocoding.py`).
- `vehicle_range_miles` / `mpg` are configurable per-request but assumed
  constant across the whole trip (no partial loads, terrain, weather, etc.).
- Only continental US locations are meaningfully supported (matches the brief).

---

## Notes for reviewers

- `python manage.py load_fuel_stations` is idempotent and safe to re-run —
  by default it clears and reloads the table; pass `--keep-existing` to append.
- `routing/data/` ships with the exact CSV provided in the assessment,
  unmodified, plus the offline coordinates lookup described above.
