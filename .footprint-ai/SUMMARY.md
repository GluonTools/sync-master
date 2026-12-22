<!-- footprint-ai tokens:69895428 -->
# AI footprint

This repository was built with about **69.9 M tokens** of AI assistance (446,424 generated; the rest is context the assistant read, 67,294,113 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| Energy | 0.32 kWh | **1.3 kWh** | 6.8 kWh |
| CO₂e (United States grid, 2025, 384 g/kWh) | 0.12 kg | **0.51 kg** | 2.6 kg |
| Water | 0.42 L | **4.8 L** | 41 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| CO₂e | km in an average petrol car | 0.72 | **3.0** | 15.4 |
|  | km by high-speed train in France (TGV) | 53.1 | **224** | 1,142 |
|  | one-way flights Paris–London, one passenger (≈344 km) | 0.0023 (1 in 426) | **0.0099 (1 in 101)** | 0.05 (1 in 20) |
|  | one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00014 (1 in 7,047) | **0.0006 (1 in 1,673)** | 0.0031 (1 in 328) |
| Energy | kettles of 1 L boiled | 3.2 | **13.4** | 68.3 |
|  | smartphone charges | 16.7 | **70.4** | 360 |
|  | washing-machine cycles (their electricity) | 0.58 (1 in 2) | **2.4** | 12.4 |
|  | km in an electric car | 1.7 | **7.0** | 35.8 |
| Water | minutes under a standard shower head | 0.044 (1 in 23) | **0.51 (1 in 2)** | 4.3 |
|  | washing-machine cycles (their water) | 0.012 (1 in 87) | **0.13 (1 in 7)** | 1.1 |
|  | baths | 0.0052 (1 in 192) | **0.06 (1 in 17)** | 0.51 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 1 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-22
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
