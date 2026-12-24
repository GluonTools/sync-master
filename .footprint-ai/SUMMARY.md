<!-- footprint-ai tokens:93522336 -->
# AI footprint

💬 This repository was built with about **93.5 M tokens** of AI assistance (720,950 generated; the rest is context the assistant read, 89,624,218 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.47 kWh | **2 kWh** | 9.9 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.18 kg | **0.75 kg** | 3.8 kg |
| 💧 Water | 0.62 L | **7.1 L** | 60 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.1 | **4.4** | 22.4 |
|  | 🚄 km by high-speed train in France (TGV) | 78.8 | **328** | 1,658 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0035 (1 in 287) | **0.014 (1 in 69)** | 0.073 (1 in 14) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00021 (1 in 4,747) | **0.00088 (1 in 1,142)** | 0.0044 (1 in 226) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.7 | **19.6** | 99.2 |
|  | 📱 smartphone charges | 24.8 | **103** | 522 |
|  | 🧺 washing-machine cycles (their electricity) | 0.86 | **3.6** | 18.0 |
|  | 🔌 km in an electric car | 2.5 | **10.3** | 51.9 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.065 (1 in 15) | **0.74** | 6.3 |
|  | 🧺 washing-machine cycles (their water) | 0.017 (1 in 58) | **0.2 (1 in 5)** | 1.7 |
|  | 🛁 baths | 0.0077 (1 in 130) | **0.088 (1 in 11)** | 0.75 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
