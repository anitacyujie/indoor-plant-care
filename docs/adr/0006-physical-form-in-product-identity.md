# Include physical form in product identity

A maker can sell a liquid and granules under the same brand and name. Dose units and application differ, so they are different products rather than formulation versions. A product is therefore unique by brand, name and physical form, ignoring case.

Legacy supplements have an unknown form. An unknown form conflicts with any form of the same brand and name, so the grower fills in the missing form instead of registering a likely duplicate. The database index treats unknown as one value, so two unknown forms also conflict. The conflict between an unknown and a known form spans rows. The API enforces it, and a direct database write can bypass it.

## Considered Options

- Keep brand and name unique and let the grower put the form in the name. This was simpler but made one product name carry two facts.
- Allow an unknown form to coexist with a known one. This would hide likely duplicates in the picker.
