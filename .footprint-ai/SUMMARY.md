<!-- footprint-ai tokens:79823941 -->
# AI footprint

💬 This repository was built with about **79.8 M tokens** of AI assistance (589,748 generated; the rest is context the assistant read, 76,400,758 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.4 kWh | **1.7 kWh** | 8.4 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.16 kg | **0.65 kg** | 3.2 kg |
| 💧 Water | 0.53 L | **6.1 L** | 51 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.92 | **3.8** | 19.1 |
|  | 🚄 km by high-speed train in France (TGV) | 67.7 | **282** | 1,410 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.003 (1 in 334) | **0.012 (1 in 80)** | 0.062 (1 in 16) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00018 (1 in 5,526) | **0.00076 (1 in 1,324)** | 0.0038 (1 in 265) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.0 | **16.9** | 84.4 |
|  | 📱 smartphone charges | 21.3 | **88.9** | 444 |
|  | 🧺 washing-machine cycles (their electricity) | 0.74 | **3.1** | 15.3 |
|  | 🔌 km in an electric car | 2.1 | **8.8** | 44.2 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.056 (1 in 18) | **0.64 (1 in 2)** | 5.3 |
|  | 🧺 washing-machine cycles (their water) | 0.015 (1 in 68) | **0.17 (1 in 6)** | 1.4 |
|  | 🛁 baths | 0.0066 (1 in 151) | **0.076 (1 in 13)** | 0.63 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
