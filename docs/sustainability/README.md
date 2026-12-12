# Sustainability

Sustainability claims must distinguish design estimate, commissioning measurement, monthly operating measurement, and annual audited report.

Source data:

- [sustainability-metrics.csv](../../data/sustainability/sustainability-metrics.csv)

Core artifacts:

- [PUE/WUE/CUE measurement boundary](pue-wue-cue-measurement-boundary.md)
- [Metering plan](metering-plan.md)
- [Carbon accounting](carbon-accounting.md)
- [Renewable energy procurement](renewable-energy-procurement.md)
- [Water strategy](water-strategy.md)
- [Heat reuse feasibility](heat-reuse-feasibility.md)
- [Circularity and e-waste](circularity-and-e-waste.md)
- [Battery lifecycle and recycling](battery-lifecycle-and-recycling.md)
- [Sustainability report template](sustainability-report-template.md)

## Checking a national workload against a site

The [Iraq service example](../../data/ai-ready/README.md#what-happens-after-power-returns) estimates facility electricity from IT kWh multiplied by power usage effectiveness. Compare IT and facility meter readings for the same interval and boundary before replacing that ratio. The example's `used_gwh` already includes overhead. Applying the ratio again would count cooling twice.
