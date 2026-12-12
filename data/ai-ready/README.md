# AI-Ready Data

Machine-readable planning data for high-density and AI-ready deployments.

- `high-density-rack-classes.csv` defines rack classes, power density, cooling requirements, network target, and evidence needed before use.

The [Iraq workload scenario](iraq-workload.json) supplies hypothetical per-user electricity, licence, support, training, availability and shared annual facility limits to Cylinder Seal's national comparison. It excludes the Baghdad city records service already counted by EcoCollect. The cost calculation uses the [Iraq example energy price](../country-profiles/iraq-example.json). Neither input establishes available national capacity. Refresh both snapshots together through the national study's `sync_inputs.py` and rerun its workload tests.

[The workload calculation](../../scripts/iraq_workload.py) limits users to facility energy and charges onboarding only on net additions. Costs are USD millions per year. The national study applies availability to affected task hours. Run `python3 -B -m unittest discover -s scripts -p test_iraq_workload.py -v` from the repository root.
