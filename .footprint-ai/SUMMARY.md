<!-- footprint-ai tokens:57902403 -->
# AI footprint

This repository was built with about **57.9 M tokens** of AI assistance (298,145 generated; the rest is context the assistant read, 55,783,999 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| Energy | 0.25 kWh | **1.1 kWh** | 5.4 kWh |
| CO₂e (United States grid, 2025, 384 g/kWh) | 0.096 kg | **0.41 kg** | 2.1 kg |
| Water | 0.33 L | **3.9 L** | 32 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| CO₂e | km in an average petrol car | 0.56 (1 in 2) | **2.4** | 12.1 |
|  | km by high-speed train in France (TGV) | 41.7 | **178** | 895 |
|  | one-way flights Paris–London, one passenger (≈344 km) | 0.0018 (1 in 542) | **0.0079 (1 in 127)** | 0.04 (1 in 25) |
|  | one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00011 (1 in 8,956) | **0.00048 (1 in 2,095)** | 0.0024 (1 in 418) |
| Energy | kettles of 1 L boiled | 2.5 | **10.7** | 53.6 |
|  | smartphone charges | 13.1 | **56.2** | 282 |
|  | washing-machine cycles (their electricity) | 0.45 (1 in 2) | **1.9** | 9.7 |
|  | km in an electric car | 1.3 | **5.6** | 28.0 |
| Water | minutes under a standard shower head | 0.034 (1 in 29) | **0.41 (1 in 2)** | 3.4 |
|  | washing-machine cycles (their water) | 0.0091 (1 in 110) | **0.11 (1 in 9)** | 0.9 |
|  | baths | 0.0041 (1 in 245) | **0.048 (1 in 21)** | 0.4 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted from 0 session(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-22
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
