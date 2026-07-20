import random
from routing.services.fuel_optimizer import plan_refueling, EPS
from scipy.optimize import linprog
import numpy as np


def lp_optimal_cost(stations, total_distance, range_miles, mpg):
    """Independent LP-based ground truth for cross-checking the greedy algorithm."""
    tank = range_miles / mpg
    stations = sorted(stations, key=lambda s: s["mile"])
    n = len(stations)
    if n == 0:
        return 0.0 if total_distance <= range_miles else None

    # variables x_0..x_{n-1} = gallons purchased at each station
    c = [s["price"] for s in stations]

    A_ub = []
    b_ub = []
    # cumulative fuel-level constraints: level after station k (start full, minus travel, plus purchases)
    # arrival fuel at station k >= 0  ->  tank - dist(0,k)/mpg + sum_{j<k} x_j >= 0
    # arrival fuel at destination >= 0
    # level after purchase at station k <= tank capacity -> tank - dist(0,k)/mpg + sum_{j<=k} x_j <= tank
    points = [s["mile"] for s in stations] + [total_distance]
    for idx, mile in enumerate(points):
        dist_from_start = mile
        consumed = dist_from_start / mpg
        # arrival (before any purchase at this point) >= 0
        row = [0.0] * n
        for j in range(n):
            if stations[j]["mile"] < mile - EPS:
                row[j] = -1.0
        A_ub.append(row)
        b_ub.append(tank - consumed)  # -sum(x_j for j<idx) <= tank - consumed  => arrival>=0

        if idx < n:  # it's a real station: level after purchase <= tank capacity
            row2 = [0.0] * n
            for j in range(n):
                if stations[j]["mile"] <= mile + EPS:
                    row2[j] = 1.0
            A_ub.append(row2)
            b_ub.append(consumed)  # level after purchase <= tank  =>  sum(x_j for j<=idx) <= consumed

    bounds = [(0, tank) for _ in range(n)]
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
    if not res.success:
        return None
    return res.fun


def test_within_single_tank():
    plan = plan_refueling([], total_distance=300, range_miles=500, mpg=10)
    assert plan.feasible
    assert plan.stops == []
    assert plan.total_fuel_cost == 0.0
    assert abs(plan.total_gallons_needed - 30) < EPS
    print("PASS: within single tank")


def test_two_station_prefers_cheaper_downstream():
    stations = [
        {"name": "A", "mile": 200, "price": 3.00},
        {"name": "B", "mile": 450, "price": 2.50},
    ]
    plan = plan_refueling(stations, total_distance=600, range_miles=500, mpg=10)
    assert plan.feasible
    assert len(plan.stops) == 1, plan.stops
    assert plan.stops[0].station["name"] == "B"
    assert abs(plan.stops[0].gallons_purchased - 10) < 1e-6
    assert abs(plan.total_fuel_cost - 25.0) < 1e-6
    print("PASS: prefers cheaper downstream station, buys minimal at expensive one")


def test_fills_full_when_cheapest_locally():
    # A is cheapest available in its window -> should fill completely there
    stations = [
        {"name": "A", "mile": 400, "price": 2.00},
        {"name": "B", "mile": 850, "price": 5.00},
        {"name": "C", "mile": 1200, "price": 2.10},
    ]
    plan = plan_refueling(stations, total_distance=1400, range_miles=500, mpg=10)
    assert plan.feasible
    names = [s.station["name"] for s in plan.stops]
    assert "A" in names
    a_stop = next(s for s in plan.stops if s.station["name"] == "A")
    # arrival at A had 10 gal on board (full tank minus 400mi/10mpg); topping off to
    # the 50 gal tank cap means buying 40 gal here, i.e. filled COMPLETELY (not "50 gal
    # purchased" from empty -- there's no such thing as buying past tank capacity).
    assert abs(a_stop.gallons_purchased - 40) < 1e-6, a_stop.gallons_purchased
    lp_cost = lp_optimal_cost(stations, 1400, 500, 10)
    assert abs(plan.total_fuel_cost - lp_cost) < 1e-3, (plan.total_fuel_cost, lp_cost)
    print(f"PASS: fills up completely at locally-cheapest station: {names}, "
          f"cost={plan.total_fuel_cost:.2f} matches LP optimum={lp_cost:.2f}")


def test_infeasible_gap():
    stations = [{"name": "A", "mile": 600, "price": 3.00}]
    plan = plan_refueling(stations, total_distance=1000, range_miles=500, mpg=10)
    assert not plan.feasible
    print("PASS: correctly detects infeasible gap ->", plan.note)


def test_random_matches_lp_optimum():
    random.seed(42)
    mismatches = 0
    for trial in range(150):
        range_miles = 500.0
        mpg = 10.0
        total_distance = random.uniform(510, 2000)
        n_stations = random.randint(1, 6)
        # ensure feasibility: place stations so no gap > range_miles
        miles = sorted(random.uniform(1, total_distance - 1) for _ in range(n_stations))
        # inject extra stations to guarantee feasibility (fill gaps > range)
        guaranteed = [0.0] + miles + [total_distance]
        extra = []
        for a, b in zip(guaranteed, guaranteed[1:]):
            gap = b - a
            if gap > range_miles:
                k = int(gap // range_miles) + 1
                for i in range(1, k):
                    extra.append(a + i * gap / k)
        miles = sorted(miles + extra)
        stations = [{"name": f"S{i}", "mile": m, "price": round(random.uniform(2.0, 5.0), 3)}
                    for i, m in enumerate(miles)]

        greedy = plan_refueling(stations, total_distance, range_miles, mpg)
        assert greedy.feasible, (stations, total_distance)
        lp_cost = lp_optimal_cost(stations, total_distance, range_miles, mpg)
        if lp_cost is None:
            continue
        if abs(greedy.total_fuel_cost - lp_cost) > 1e-3:
            mismatches += 1
            print(f"MISMATCH trial {trial}: greedy={greedy.total_fuel_cost:.4f} lp={lp_cost:.4f} "
                  f"dist={total_distance:.1f} stations={stations}")

    assert mismatches == 0, f"{mismatches} mismatches out of 150 trials"
    print("PASS: greedy matches LP optimum on 150 random feasible trials")


if __name__ == "__main__":
    test_within_single_tank()
    test_two_station_prefers_cheaper_downstream()
    test_fills_full_when_cheapest_locally()
    test_infeasible_gap()
    test_random_matches_lp_optimum()
    print("\nALL TESTS PASSED")
