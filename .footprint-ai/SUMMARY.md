<!-- footprint-ai tokens:82752885 -->
# AI footprint

💬 This repository was built with about **82.8 M tokens** of AI assistance (621,546 generated; the rest is context the assistant read, 79,218,923 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.42 kWh | **1.8 kWh** | 8.8 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.16 kg | **0.67 kg** | 3.4 kg |
| 💧 Water | 0.55 L | **6.3 L** | 53 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.95 | **4.0** | 19.8 |
|  | 🚄 km by high-speed train in France (TGV) | 70.2 | **293** | 1,466 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0031 (1 in 322) | **0.013 (1 in 77)** | 0.065 (1 in 15) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00019 (1 in 5,324) | **0.00078 (1 in 1,277)** | 0.0039 (1 in 255) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.2 | **17.5** | 87.7 |
|  | 📱 smartphone charges | 22.1 | **92.2** | 462 |
|  | 🧺 washing-machine cycles (their electricity) | 0.76 | **3.2** | 16.0 |
|  | 🔌 km in an electric car | 2.2 | **9.2** | 45.9 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.058 (1 in 17) | **0.67 (1 in 2)** | 5.6 |
|  | 🧺 washing-machine cycles (their water) | 0.015 (1 in 65) | **0.18 (1 in 6)** | 1.5 |
|  | 🛁 baths | 0.0069 (1 in 145) | **0.079 (1 in 13)** | 0.66 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
