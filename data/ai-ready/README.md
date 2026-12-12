# AI-Ready Data

For a site design, use the [rack classes](high-density-rack-classes.csv) and [facility guide](../../docs/ai-ready/README.md). For [Iraq's national comparison](https://github.com/modernecotech/cylinder_seal/tree/main/national), the [workload profile](iraq-workload.json) and [example tariff](../country-profiles/iraq-example.json) describe a hypothetical shared business AI service. EcoCollect already counts Baghdad's municipal records host separately.

## What happens after power returns?

**The host can renew only the seats it can afford.** In this example, a million seats are requested each year. Power rationing limits usage and fee collections for five years. Even when the host is offered all the energy requested in 2032, the first equipment replacement leaves capacity for about 322,115 seats.

| Simulated year | Offered GWh | Used GWh | Active seat equivalents | Employer cost, USD m | Replacement paid, USD m | Closing fund, USD m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2027 | 47.43 | 47.43 | 322,115 | 117.47 | 0 | 7.09 |
| 2028 | 47.43 | 47.43 | 322,115 | 59.48 | 0 | 14.17 |
| 2031 | 47.43 | 47.43 | 322,115 | 59.48 | 0 | 35.43 |
| 2032 | 147.25 | 47.43 | 322,115 | 59.48 | 35.43 | 7.09 |

The [replay script](../../scripts/iraq_power_example.py) holds demand fixed to isolate two constraints.

1. **Power.** Each active seat requires 95 IT kWh/year × 1.55 power usage effectiveness = 147.25 facility kWh/year. A million seats need 147.25 GWh, below the assumed 850 GWh annual facility ceiling. [EcoCollect's monthly allocation](https://github.com/modernecotech/EcoCollect/tree/main/national#how-shortages-affect-computing) supplies 32.21% of the request in each of twelve identical months. The quality indicator is the active fraction times 95% assumed availability, about 0.306. It cannot predict outage duration.
2. **Equipment.** The host owns the initial fleet. Each active seat pays $22 a year into the equipment fund. After five years, $35.43 million of earlier collections buys replacements at $110 per seat. The next levy starts the new fund. Charging the purchase to employers again would double count it.

The [service calculation](../../scripts/iraq_workload.py) bills imported licences at $65 per active seat, support at $80 and facility energy at $0.12/kWh, plus the levy. Onboarding costs $180 per net new seat, or $57.98 million in 2027. The CSV reports money in millions of constant model USD and retains fractional seat equivalents for reconciliation.

Actual scenario demand varies. [Cylinder Seal's adoption model](https://github.com/modernecotech/cylinder_seal/blob/main/national/people.py) admits tasks when employer gains cover first-year costs, after review and error allowances. Quality below 0.45 restricts the next request to 10% of eligible demand. The example isolates supply and cannot establish profitability or actual Iraqi capacity. Explore the [upkeep study](https://github.com/modernecotech/cylinder_seal/tree/main/national/upkeep) and [paired portfolios](https://github.com/modernecotech/cylinder_seal/tree/main/national/synergy) for effects across sectors.

## Replay the example

Run from the OpenSourceDataCentre root with Python 3.13. The workload tests alone need no companion repository.

```bash
python3 -B -m unittest discover -s scripts -p test_iraq_workload.py -v
```

For the shared example, use an adjacent EcoCollect checkout. Alternatively, set `PYTHONPATH` to `../cylinder_seal/national/inputs` to use its saved physical module and technology profile.

```bash
export PYTHONPATH=../EcoCollect/national
python3 -B scripts/iraq_power_example.py
python3 -B scripts/iraq_power_example.py --served-gwh 0
python3 -B scripts/iraq_power_example.py --served-gwh 90
python3 -B -m unittest discover -s scripts -p test_iraq_power_example.py -v
```

The default `--served-gwh 60` sets monthly supply for years one to five. With zero supply, no fees accumulate, so the sixth-year purchase and delivered service also fall to zero. More supply at 90 GWh funds a larger fleet. The [regression tests](../../scripts/test_iraq_power_example.py) check both responses and reconcile opening cash, purchases and levies.

[CI](../../.github/workflows/ci.yml) checks the example against a pinned EcoCollect revision. The [national manifest](https://github.com/modernecotech/cylinder_seal/blob/main/national/inputs/snapshots.json) lists the profiles and scripts used in the national study. With all five repositories adjacent, run `(cd ../cylinder_seal/national && python3 -B sync_inputs.py)` to check them. Refresh the workload, tariff and calculation together after an intentional change.
