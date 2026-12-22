<!-- footprint-ai tokens:68836873 -->
# AI footprint

This repository was built with about **68.8 M tokens** of AI assistance (444,133 generated; the rest is context the assistant read, 66,249,391 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| Energy | 0.32 kWh | **1.3 kWh** | 6.8 kWh |
| CO₂e (United States grid, 2025, 384 g/kWh) | 0.12 kg | **0.51 kg** | 2.6 kg |
| Water | 0.41 L | **4.8 L** | 41 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| CO₂e | km in an average petrol car | 0.71 | **3.0** | 15.3 |
|  | km by high-speed train in France (TGV) | 52.7 | **222** | 1,130 |
|  | one-way flights Paris–London, one passenger (≈344 km) | 0.0023 (1 in 429) | **0.0098 (1 in 102)** | 0.05 (1 in 20) |
|  | one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00014 (1 in 7,102) | **0.00059 (1 in 1,687)** | 0.003 (1 in 331) |
| Energy | kettles of 1 L boiled | 3.2 | **13.3** | 67.6 |
|  | smartphone charges | 16.6 | **69.8** | 356 |
|  | washing-machine cycles (their electricity) | 0.57 (1 in 2) | **2.4** | 12.3 |
|  | km in an electric car | 1.6 | **6.9** | 35.4 |
| Water | minutes under a standard shower head | 0.043 (1 in 23) | **0.5 (1 in 2)** | 4.3 |
|  | washing-machine cycles (their water) | 0.011 (1 in 87) | **0.13 (1 in 8)** | 1.1 |
|  | baths | 0.0052 (1 in 194) | **0.06 (1 in 17)** | 0.51 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 1 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-22
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
