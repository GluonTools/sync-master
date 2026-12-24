<!-- footprint-ai tokens:90816154 -->
# AI footprint

💬 This repository was built with about **90.8 M tokens** of AI assistance (681,841 generated; the rest is context the assistant read, 87,094,696 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.45 kWh | **1.9 kWh** | 9.5 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.17 kg | **0.72 kg** | 3.7 kg |
| 💧 Water | 0.59 L | **6.8 L** | 57 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.0 | **4.2** | 21.5 |
|  | 🚄 km by high-speed train in France (TGV) | 75.3 | **314** | 1,590 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0033 (1 in 300) | **0.014 (1 in 72)** | 0.07 (1 in 14) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.0002 (1 in 4,965) | **0.00084 (1 in 1,192)** | 0.0043 (1 in 235) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.5 | **18.8** | 95.1 |
|  | 📱 smartphone charges | 23.7 | **98.8** | 501 |
|  | 🧺 washing-machine cycles (their electricity) | 0.82 | **3.4** | 17.3 |
|  | 🔌 km in an electric car | 2.4 | **9.8** | 49.8 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.062 (1 in 16) | **0.71** | 6.0 |
|  | 🧺 washing-machine cycles (their water) | 0.016 (1 in 61) | **0.19 (1 in 5)** | 1.6 |
|  | 🛁 baths | 0.0074 (1 in 136) | **0.085 (1 in 12)** | 0.72 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
