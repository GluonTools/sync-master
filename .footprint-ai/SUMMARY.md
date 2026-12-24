<!-- footprint-ai tokens:89374457 -->
# AI footprint

💬 This repository was built with about **89.4 M tokens** of AI assistance (675,386 generated; the rest is context the assistant read, 85,666,839 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.45 kWh | **1.9 kWh** | 9.4 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.17 kg | **0.72 kg** | 3.6 kg |
| 💧 Water | 0.59 L | **6.7 L** | 57 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.0 | **4.2** | 21.3 |
|  | 🚄 km by high-speed train in France (TGV) | 74.7 | **311** | 1,573 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0033 (1 in 303) | **0.014 (1 in 73)** | 0.07 (1 in 14) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.0002 (1 in 5,003) | **0.00083 (1 in 1,201)** | 0.0042 (1 in 238) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.5 | **18.6** | 94.1 |
|  | 📱 smartphone charges | 23.5 | **98.0** | 495 |
|  | 🧺 washing-machine cycles (their electricity) | 0.81 | **3.4** | 17.1 |
|  | 🔌 km in an electric car | 2.3 | **9.7** | 49.3 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.062 (1 in 16) | **0.71** | 6.0 |
|  | 🧺 washing-machine cycles (their water) | 0.016 (1 in 61) | **0.19 (1 in 5)** | 1.6 |
|  | 🛁 baths | 0.0073 (1 in 137) | **0.084 (1 in 12)** | 0.71 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
