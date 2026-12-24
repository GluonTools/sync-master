<!-- footprint-ai tokens:94379897 -->
# AI footprint

💬 This repository was built with about **94.4 M tokens** of AI assistance (730,688 generated; the rest is context the assistant read, 90,309,291 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.49 kWh | **2 kWh** | 10 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.19 kg | **0.78 kg** | 3.9 kg |
| 💧 Water | 0.64 L | **7.3 L** | 61 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.1 | **4.6** | 22.9 |
|  | 🚄 km by high-speed train in France (TGV) | 81.1 | **337** | 1,691 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0036 (1 in 279) | **0.015 (1 in 67)** | 0.075 (1 in 13) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00022 (1 in 4,611) | **0.0009 (1 in 1,109)** | 0.0045 (1 in 221) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.9 | **20.2** | 101 |
|  | 📱 smartphone charges | 25.5 | **106** | 533 |
|  | 🧺 washing-machine cycles (their electricity) | 0.88 | **3.7** | 18.4 |
|  | 🔌 km in an electric car | 2.5 | **10.6** | 53.0 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.067 (1 in 15) | **0.77** | 6.4 |
|  | 🧺 washing-machine cycles (their water) | 0.018 (1 in 57) | **0.2 (1 in 5)** | 1.7 |
|  | 🛁 baths | 0.0079 (1 in 126) | **0.091 (1 in 11)** | 0.76 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
