<!-- footprint-ai tokens:9633102 -->
# AI footprint

This repository was built with about **9.6 M tokens** of AI assistance (60,157 generated; the rest is context the assistant read, 9,432,273 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| Energy | 0.033 kWh | **0.14 kWh** | 0.82 kWh |
| CO₂e (United States grid, 2025, 384 g/kWh) | 0.013 kg | **0.053 kg** | 0.32 kg |
| Water | 0.043 L | **0.5 L** | 4.9 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| CO₂e | km in an average petrol car | 0.075 (1 in 13) | **0.31 (1 in 3)** | 1.9 |
|  | km by high-speed train in France (TGV) | 5.5 | **23.2** | 137 |
|  | one-way flights Paris–London, one passenger (≈344 km) | 0.00024 (1 in 4,102) | **0.001 (1 in 976)** | 0.0061 (1 in 165) |
|  | one-way flights Paris–New York, one passenger (≈5,840 km) | 1.5e-05 (1 in 67,844) | **6.2e-05 (1 in 16,148)** | 0.00037 (1 in 2,722) |
| Energy | kettles of 1 L boiled | 0.33 (1 in 3) | **1.4** | 8.2 |
|  | smartphone charges | 1.7 | **7.3** | 43.3 |
|  | washing-machine cycles (their electricity) | 0.06 (1 in 17) | **0.25 (1 in 4)** | 1.5 |
|  | km in an electric car | 0.17 (1 in 6) | **0.73** | 4.3 |
| Water | minutes under a standard shower head | 0.0045 (1 in 220) | **0.053 (1 in 19)** | 0.52 (1 in 2) |
|  | washing-machine cycles (their water) | 0.0012 (1 in 834) | **0.014 (1 in 72)** | 0.14 (1 in 7) |
|  | baths | 0.00054 (1 in 1,853) | **0.0063 (1 in 160)** | 0.062 (1 in 16) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted from 0 session(s)
- Plus 1 entry added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-22
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
