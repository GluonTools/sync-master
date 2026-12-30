<!-- footprint-ai tokens:117562820 -->
# AI footprint

💬 This repository was built with about **117.6 M tokens** of AI assistance (969,136 generated; the rest is context the assistant read, 112,084,427 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.64 kWh | **2.7 kWh** | 13 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.25 kg | **1 kg** | 5 kg |
| 💧 Water | 0.84 L | **9.6 L** | 79 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.4 | **6.0** | 29.7 |
|  | 🚄 km by high-speed train in France (TGV) | 107 | **444** | 2,194 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0047 (1 in 211) | **0.02 (1 in 51)** | 0.097 (1 in 10) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00029 (1 in 3,492) | **0.0012 (1 in 843)** | 0.0059 (1 in 170) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 6.4 | **26.5** | 131 |
|  | 📱 smartphone charges | 33.7 | **140** | 691 |
|  | 🧺 washing-machine cycles (their electricity) | 1.2 | **4.8** | 23.9 |
|  | 🔌 km in an electric car | 3.4 | **13.9** | 68.7 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.088 (1 in 11) | **1.0** | 8.3 |
|  | 🧺 washing-machine cycles (their water) | 0.023 (1 in 43) | **0.27 (1 in 4)** | 2.2 |
|  | 🛁 baths | 0.01 (1 in 95) | **0.12 (1 in 8)** | 0.99 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-30
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
