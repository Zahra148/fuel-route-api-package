import json

from django.shortcuts import render
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from routing.exceptions import RoutePlanningError
from routing.serializers import RoutePlanRequestSerializer
from routing.services.route_planner import plan_route


class RoutePlanView(APIView):
    """
    POST /api/route/plan/

    Given a start and finish location (either free-text addresses or raw
    coordinates) within the USA, returns the driving route, the optimal
    (cost-minimizing) fuel stops needed given a configurable vehicle range
    and fuel economy, and the total projected fuel spend.
    """

    def post(self, request):
        serializer = RoutePlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = plan_route(
            start_text=data.get("start"),
            start_lat=data.get("start_lat"),
            start_lng=data.get("start_lng"),
            finish_text=data.get("finish"),
            finish_lat=data.get("finish_lat"),
            finish_lng=data.get("finish_lng"),
            vehicle_range_miles=data.get("vehicle_range_miles"),
            mpg=data.get("mpg"),
        )
        return Response(result, status=status.HTTP_200_OK)


def map_view(request):
    """
    GET /map/?start=...&finish=...

    Bonus visual demo (not required by the API contract): renders the same
    route-planning result on an interactive Leaflet map, for easy eyeballing
    during the Loom walkthrough. Uses only free OpenStreetMap tiles, loaded
    client-side -- no extra calls from the backend.
    """
    start_query = request.GET.get("start", "").strip()
    finish_query = request.GET.get("finish", "").strip()

    if not start_query and not finish_query:
        # First visit to the page, nothing submitted yet.
        return render(request, "routing/map.html", {
            "error": None, "has_result": False, "start_query": "", "finish_query": "",
        })
    if not start_query or not finish_query:
        return render(request, "routing/map.html", {
            "error": "Please provide both a start and finish location.", "has_result": False,
        })

    try:
        result = plan_route(start_text=start_query, finish_text=finish_query)
    except RoutePlanningError as exc:
        return render(request, "routing/map.html", {"error": exc.message, "has_result": False})

    fuel_plan = result["fuel_plan"]
    context = {
        "error": None,
        "has_result": True,
        "start_query": start_query,
        "finish_query": finish_query,
        "start_label": result["start"]["resolved_address"],
        "finish_label": result["finish"]["resolved_address"],
        "start_lat": result["start"]["lat"],
        "start_lng": result["start"]["lng"],
        "finish_lat": result["finish"]["lat"],
        "finish_lng": result["finish"]["lng"],
        "distance_miles": result["distance_miles"],
        "duration_hours": result["duration_hours"],
        "total_gallons_needed": fuel_plan.get("total_gallons_needed", "-"),
        "total_gallons_purchased": fuel_plan.get("total_gallons_purchased", "-"),
        "total_fuel_cost_usd": fuel_plan.get("total_fuel_cost_usd", "-"),
        "stop_count": len(fuel_plan.get("stops", [])),
        "stops": fuel_plan.get("stops", []),
        "route_geometry": result["route_geometry"],       # raw object, not pre-dumped
        "stops_data": fuel_plan.get("stops", []),          # raw object, not pre-dumped
    }
    return render(request, "routing/map.html", context)