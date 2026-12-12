"""Trace a synthetic monthly dispatch through six years of AI service and renewal.

From OpenSourceDataCentre, point PYTHONPATH at EcoCollect/national or at the
equivalent offline snapshots in cylinder_seal/national/inputs. No network calls.
"""

import argparse
import csv
import json
import sys
from math import isfinite
from pathlib import Path

from iraq_workload import service, workload

DATA = Path(__file__).resolve().parents[1] / "data"


def simulate(served_gwh=60):
    """Hold requested seats fixed to isolate the power and renewal constraints."""
    if not isfinite(served_gwh) or not 0 <= served_gwh <= 100:
        raise ValueError("Monthly supply to the base load must be between 0 and 100 GWh")
    import physical

    tech = json.loads(Path(physical.__file__).with_name("technology.json").read_bytes())
    profile = json.loads((DATA / "ai-ready/iraq-workload.json").read_bytes())
    site = json.loads((DATA / "country-profiles/iraq-example.json").read_bytes())
    if tech["contract"] != profile["contract"]:
        raise ValueError("Different resource and service contracts")

    requested = 1_000_000
    annual = workload(profile, site, requested, 0)["gwh"]
    slots = physical.allocate(
        tech,
        {"load_gwh": 100, "rail_gwh": 1, "host_gwh": 1, "served_gwh": served_gwh},
        {"water": 2, "repair": 2, "digital": 2},
        annual / 12,
    )
    prior = 0
    equipment = {}
    life = profile["equipment_life_years"]
    rows = []
    for age in range(life + 1):
        # Twelve identical dispatch months per year, then full power is offered
        # in the first renewal year. The earlier fleet fund can still bind.
        offer = annual * slots["computing"] if age < life else annual
        opening = equipment.get("cash", 0)
        bill = service(profile, site, requested, prior, offer, equipment, age)
        prior = bill["users"]
        rows.append(
            {
                "year": 2027 + age,
                "offered_gwh": offer,
                "used_gwh": bill["gwh"],
                "active_seats": bill["users"],
                "quality": bill["quality"],
                "cost_m": bill["cost"],
                "training_m": bill["training"],
                "licences_m": bill["fx"],
                "opening_fund_m": opening,
                "renewal_m": bill["renewal"],
                "levy_m": bill["levy"],
                "closing_fund_m": bill["equipment_cash"],
            }
        )
    return slots, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--served-gwh", type=float, default=60, help="Monthly supply in years 1–5, 0 to 100 GWh"
    )
    args = parser.parse_args()
    try:
        _, history = simulate(args.served_gwh)
    except (ModuleNotFoundError, ValueError) as exc:
        parser.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=history[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(history)
