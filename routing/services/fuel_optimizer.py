"""
Prototype of the core fuel-stop optimization algorithm.
Will be moved into the Django app once validated.
"""
from dataclasses import dataclass, field
from typing import List, Optional

EPS = 1e-6


@dataclass
class Stop:
    station: dict
    mile: float
    gallons_purchased: float
    cost: float


@dataclass
class FuelPlan:
    feasible: bool
    stops: List[Stop] = field(default_factory=list)
    total_gallons_needed: Optional[float] = None      # fuel consumed for whole trip
    total_gallons_purchased: Optional[float] = None   # fuel actually bought en route
    total_fuel_cost: Optional[float] = None
    note: Optional[str] = None


def plan_refueling(stations, total_distance, range_miles=500.0, mpg=10.0):
    """
    Greedy optimal refueling plan (the classic "vehicle refueling problem" greedy,
    optimal for continuous/fractional fill amounts and a hard tank-capacity constraint).

    Assumption: the vehicle begins the trip with a FULL tank (range_miles worth of
    fuel). That starting fuel is treated as already paid for / pre-existing, and is
    not included in total_fuel_cost.

    Rule applied at every station reached, in mile order:
      - If a station cheaper than the current one exists within range_miles ahead,
        buy only enough fuel here to reach the NEAREST such cheaper station (not
        necessarily the globally cheapest one in the window -- overshooting past a
        nearer, still-cheaper-than-here station would mean paying today's higher
        price for miles that could instead be bought at that nearer, lower price).
      - Else, if the destination is reachable within range_miles, buy only enough to
        arrive (no need to overbuy since the trip is about to end).
      - Else (this station is at least as cheap as everything reachable within its
        own range, and the destination is still out of reach), fill the tank
        completely -- this never wastes fuel because by definition more than a full
        tank's range is still needed.
    """
    tank_capacity_gal = range_miles / mpg

    if total_distance <= range_miles + EPS:
        gallons_needed = total_distance / mpg
        return FuelPlan(
            feasible=True,
            stops=[],
            total_gallons_needed=gallons_needed,
            total_gallons_purchased=0.0,
            total_fuel_cost=0.0,
            note="Trip fits within a single full tank; no refueling stop is required en route.",
        )

    stations = sorted(
        [s for s in stations if -EPS <= s["mile"] <= total_distance + EPS],
        key=lambda s: s["mile"],
    )

    # Feasibility: no gap between consecutive fuel opportunities may exceed range_miles.
    prev_mile = 0.0
    for s in stations:
        if s["mile"] - prev_mile > range_miles + EPS:
            return FuelPlan(
                feasible=False,
                note=(
                    f"No fuel station available within {range_miles:.0f} miles between "
                    f"mile {prev_mile:.1f} and mile {s['mile']:.1f} of the route. "
                    f"Trip is not completable with a {range_miles:.0f}-mile vehicle range."
                ),
            )
        prev_mile = s["mile"]
    if total_distance - prev_mile > range_miles + EPS:
        return FuelPlan(
            feasible=False,
            note=(
                f"No fuel station within range of the destination "
                f"(final {total_distance - prev_mile:.1f} mile leg exceeds the "
                f"{range_miles:.0f}-mile vehicle range)."
            ),
        )

    position = 0.0
    gallons = tank_capacity_gal
    stops: List[Stop] = []
    total_cost = 0.0

    for idx, station in enumerate(stations):
        dist = station["mile"] - position
        gallons -= dist / mpg
        gallons = max(gallons, 0.0)
        position = station["mile"]

        remaining = total_distance - position
        if gallons * mpg >= remaining - EPS:
            break  # already carrying enough fuel to finish; no more purchases needed

        reach_limit = position + range_miles
        dest_in_reach = remaining <= range_miles + EPS
        window = [s for s in stations[idx + 1:] if s["mile"] <= reach_limit + EPS]
        nearest_cheaper_ahead = next(
            (s for s in window if s["price"] < station["price"] - EPS), None
        )

        if nearest_cheaper_ahead is not None:
            target_mile = nearest_cheaper_ahead["mile"]
        elif dest_in_reach:
            target_mile = total_distance
        else:
            target_mile = None  # nothing cheaper ahead and can't finish yet -> fill up

        if target_mile is not None:
            gallons_needed = (target_mile - position) / mpg
            buy = max(0.0, min(gallons_needed - gallons, tank_capacity_gal - gallons))
        else:
            buy = max(0.0, tank_capacity_gal - gallons)

        if buy > EPS:
            cost = buy * station["price"]
            gallons += buy
            total_cost += cost
            stops.append(Stop(station=station, mile=position, gallons_purchased=buy, cost=cost))

    total_gallons_needed = total_distance / mpg
    total_gallons_purchased = sum(s.gallons_purchased for s in stops)
    return FuelPlan(
        feasible=True,
        stops=stops,
        total_gallons_needed=total_gallons_needed,
        total_gallons_purchased=total_gallons_purchased,
        total_fuel_cost=total_cost,
        note=None,
    )
