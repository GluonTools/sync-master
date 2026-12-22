<!-- footprint-ai tokens:65778783 -->
# AI footprint

This repository was built with about **65.8 M tokens** of AI assistance (432,183 generated; the rest is context the assistant read, 63,214,790 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| Energy | 0.31 kWh | **1.3 kWh** | 6.6 kWh |
| CO₂e (United States grid, 2025, 384 g/kWh) | 0.12 kg | **0.5 kg** | 2.5 kg |
| Water | 0.4 L | **4.7 L** | 39 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| CO₂e | km in an average petrol car | 0.7 | **2.9** | 14.8 |
|  | km by high-speed train in France (TGV) | 51.5 | **217** | 1,096 |
|  | one-way flights Paris–London, one passenger (≈344 km) | 0.0023 (1 in 439) | **0.0096 (1 in 104)** | 0.048 (1 in 21) |
|  | one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00014 (1 in 7,256) | **0.00058 (1 in 1,725)** | 0.0029 (1 in 341) |
| Energy | kettles of 1 L boiled | 3.1 | **13.0** | 65.6 |
|  | smartphone charges | 16.2 | **68.2** | 345 |
|  | washing-machine cycles (their electricity) | 0.56 (1 in 2) | **2.4** | 11.9 |
|  | km in an electric car | 1.6 | **6.8** | 34.3 |
| Water | minutes under a standard shower head | 0.042 (1 in 24) | **0.49 (1 in 2)** | 4.2 |
|  | washing-machine cycles (their water) | 0.011 (1 in 89) | **0.13 (1 in 8)** | 1.1 |
|  | baths | 0.005 (1 in 198) | **0.059 (1 in 17)** | 0.49 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 1 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-22
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
