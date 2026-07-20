"""
Orchestrates a full route-planning request:
  1. Resolve start/finish to coordinates (geocode only if text was given).
  2. Fetch the driving route (ONE call to the routing provider).
  3. Match candidate fuel stations from the DB onto the route (no external calls).
  4. Run the greedy optimal refueling plan (pure computation, no external calls).

External call budget per fresh request:
  - 0-2 geocoding calls (0 if coordinates were supplied directly for both ends,
    cached/skipped for repeated addresses)
  - exactly 1 directions/routing call
That's within the "one call ideal, two or three acceptable" requirement, and
callers can hit the true "one call" path by passing coordinates directly.
"""
from dataclasses import dataclass

from django.conf import settings

from routing.models import FuelStation
from routing.services import directions as directions_service
from routing.services import geocoding as geocoding_service
from routing.services.fuel_optimizer import plan_refueling
from routing.services.route_matcher import match_stations_to_route


@dataclass
class Endpoint:
    label: str
    lat: float
    lng: float


def _resolve_endpoint(text, lat, lng, geocode_calls):
    if lat is not None and lng is not None:
        return Endpoint(label=f"{lat:.5f},{lng:.5f}", lat=lat, lng=lng), geocode_calls
    result = geocoding_service.geocode(text)
    return Endpoint(label=result.display_name, lat=result.lat, lng=result.lng), geocode_calls + 1


def plan_route(
    *,
    start_text=None, start_lat=None, start_lng=None,
    finish_text=None, finish_lat=None, finish_lng=None,
    vehicle_range_miles=None, mpg=None,
):
    """Returns a plain dict, ready to be handed to the response serializer."""
    vehicle_range_miles = vehicle_range_miles or settings.DEFAULT_VEHICLE_RANGE_MILES
    mpg = mpg or settings.DEFAULT_VEHICLE_MPG

    geocode_calls = 0
    start, geocode_calls = _resolve_endpoint(start_text, start_lat, start_lng, geocode_calls)
    finish, geocode_calls = _resolve_endpoint(finish_text, finish_lat, finish_lng, geocode_calls)

    route = directions_service.get_driving_route(start.lat, start.lng, finish.lat, finish.lng)
    directions_calls = 1

    matched_stations = match_stations_to_route(route.coordinates, FuelStation.objects.all())
    fuel_plan = plan_refueling(matched_stations, route.distance_miles, range_miles=vehicle_range_miles, mpg=mpg)

    return {
        "start": {"query": start_text, "resolved_address": start.label, "lat": start.lat, "lng": start.lng},
        "finish": {"query": finish_text, "resolved_address": finish.label, "lat": finish.lat, "lng": finish.lng},
        "distance_miles": round(route.distance_miles, 1),
        "duration_hours": round(route.duration_hours, 2),
        "route_geometry": {
            "type": "LineString",
            "coordinates": [[lng, lat] for lat, lng in route.coordinates],  # GeoJSON order
        },
        "vehicle": {
            "range_miles": vehicle_range_miles,
            "mpg": mpg,
            "tank_capacity_gallons": round(vehicle_range_miles / mpg, 2),
        },
        "fuel_plan": _serialize_fuel_plan(fuel_plan),
        "external_api_calls": {"geocoding": geocode_calls, "directions": directions_calls},
    }


def _serialize_fuel_plan(fuel_plan):
    if not fuel_plan.feasible:
        return {"feasible": False, "note": fuel_plan.note, "stops": []}

    return {
        "feasible": True,
        "note": fuel_plan.note,
        "total_gallons_needed": round(fuel_plan.total_gallons_needed, 2),
        "total_gallons_purchased": round(fuel_plan.total_gallons_purchased, 2),
        "total_fuel_cost_usd": round(fuel_plan.total_fuel_cost, 2),
        "stops": [
            {
                "sequence": i + 1,
                "mile_marker": round(stop.mile, 1),
                "gallons_purchased": round(stop.gallons_purchased, 2),
                "price_per_gallon": stop.station["price"],
                "cost_usd": round(stop.cost, 2),
                "station": {
                    "id": stop.station["id"],
                    "name": stop.station["name"],
                    "address": stop.station["address"],
                    "city": stop.station["city"],
                    "state": stop.station["state"],
                    "lat": stop.station["lat"],
                    "lng": stop.station["lng"],
                },
            }
            for i, stop in enumerate(fuel_plan.stops)
        ],
    }
