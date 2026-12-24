<!-- footprint-ai tokens:84223347 -->
# AI footprint

💬 This repository was built with about **84.2 M tokens** of AI assistance (631,778 generated; the rest is context the assistant read, 80,662,951 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.43 kWh | **1.8 kWh** | 8.9 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.16 kg | **0.68 kg** | 3.4 kg |
| 💧 Water | 0.56 L | **6.4 L** | 54 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.96 | **4.0** | 20.1 |
|  | 🚄 km by high-speed train in France (TGV) | 71.1 | **296** | 1,488 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0031 (1 in 318) | **0.013 (1 in 76)** | 0.066 (1 in 15) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00019 (1 in 5,262) | **0.00079 (1 in 1,263)** | 0.004 (1 in 251) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.3 | **17.7** | 89.0 |
|  | 📱 smartphone charges | 22.4 | **93.3** | 468 |
|  | 🧺 washing-machine cycles (their electricity) | 0.77 | **3.2** | 16.2 |
|  | 🔌 km in an electric car | 2.2 | **9.3** | 46.6 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.059 (1 in 17) | **0.67** | 5.6 |
|  | 🧺 washing-machine cycles (their water) | 0.015 (1 in 65) | **0.18 (1 in 6)** | 1.5 |
|  | 🛁 baths | 0.007 (1 in 144) | **0.08 (1 in 13)** | 0.67 (1 in 1) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
