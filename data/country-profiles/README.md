# Country Profiles

This directory contains example planning profiles for country-specific datacentre assumptions.

These files are not official national datasets. Treat every value as a placeholder until it is replaced with measured utility data, local engineering input, procurement quotes, authority requirements, and operator experience.

Each profile covers:

- grid reliability;
- climate and water stress;
- energy and fuel assumptions;
- procurement multipliers;
- sovereignty requirements.

The profile shape is documented in [Country Site Profile Guide](../../docs/deployment/country-site-profile-guide.md).

## Iraq electricity assumptions

In [iraq-example.json](iraq-example.json), zero monthly outage hours is a placeholder alongside high outage risk and unknown voltage stability. The [national AI service](../ai-ready/README.md) reads the USD 0.12/kWh tariff. EcoCollect supplies the rationing calculation. Replace the placeholder with local utility records before estimating backup hours or fuel for a site.
