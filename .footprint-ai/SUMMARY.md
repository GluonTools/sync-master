<!-- footprint-ai tokens:92307509 -->
# AI footprint

💬 This repository was built with about **92.3 M tokens** of AI assistance (704,596 generated; the rest is context the assistant read, 88,482,722 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.46 kWh | **1.9 kWh** | 9.7 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.18 kg | **0.74 kg** | 3.7 kg |
| 💧 Water | 0.61 L | **6.9 L** | 59 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.0 | **4.4** | 22.0 |
|  | 🚄 km by high-speed train in France (TGV) | 77.3 | **322** | 1,629 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0034 (1 in 292) | **0.014 (1 in 70)** | 0.072 (1 in 14) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00021 (1 in 4,836) | **0.00086 (1 in 1,162)** | 0.0044 (1 in 230) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.6 | **19.2** | 97.5 |
|  | 📱 smartphone charges | 24.3 | **101** | 513 |
|  | 🧺 washing-machine cycles (their electricity) | 0.84 | **3.5** | 17.7 |
|  | 🔌 km in an electric car | 2.4 | **10.1** | 51.0 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.064 (1 in 16) | **0.73** | 6.2 |
|  | 🧺 washing-machine cycles (their water) | 0.017 (1 in 59) | **0.19 (1 in 5)** | 1.6 |
|  | 🛁 baths | 0.0076 (1 in 132) | **0.087 (1 in 12)** | 0.73 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
