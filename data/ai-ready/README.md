# AI-Ready Data

Machine-readable planning data for high-density and AI-ready deployments.

- `high-density-rack-classes.csv` defines rack classes, power density, cooling requirements, network target, and evidence needed before use.

The [Iraq workload scenario](iraq-workload.json) supplies hypothetical per-user electricity, licence, support, training, availability and shared annual facility limits to Cylinder Seal's national comparison. It excludes the Baghdad city records service already counted by EcoCollect. The cost calculation uses the [Iraq example energy price](../country-profiles/iraq-example.json). Neither input establishes available national capacity. Refresh both snapshots together through the national study's `sync_inputs.py` and rerun its workload tests.

[The workload calculation](../../scripts/iraq_workload.py) limits users to facility energy and charges onboarding only on net additions. Costs are USD millions per year. The national study applies availability to affected task hours. Run `python3 -B -m unittest discover -s scripts -p test_iraq_workload.py -v` from the repository root.

The national model calls `service` with delivered GWh and the host's equipment account. Subscriptions pay an assumed $22 per active seat each year into a separate equipment fund. Every five years the fund buys replacements at $110 per seat. Initial capacity is an assumed existing fleet. There is no free replacement or capacity growth. Lost service reduces paid active seats, quality and the next fleet size. Renewal is a draw on prior collections. The integrator records imported equipment when bought and evaluates the benefit of each application separately. Run `python3 -B -m unittest discover -s scripts -p test_iraq_workload.py`.
