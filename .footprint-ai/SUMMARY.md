<!-- footprint-ai tokens:99174483 -->
# AI footprint

💬 This repository was built with about **99.2 M tokens** of AI assistance (771,234 generated; the rest is context the assistant read, 94,813,785 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.52 kWh | **2.1 kWh** | 11 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.2 kg | **0.82 kg** | 4.1 kg |
| 💧 Water | 0.68 L | **7.7 L** | 64 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.2 | **4.9** | 24.2 |
|  | 🚄 km by high-speed train in France (TGV) | 86.2 | **359** | 1,789 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0038 (1 in 262) | **0.016 (1 in 63)** | 0.079 (1 in 13) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00023 (1 in 4,336) | **0.00096 (1 in 1,043)** | 0.0048 (1 in 209) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 5.2 | **21.5** | 107 |
|  | 📱 smartphone charges | 27.2 | **113** | 564 |
|  | 🧺 washing-machine cycles (their electricity) | 0.94 | **3.9** | 19.5 |
|  | 🔌 km in an electric car | 2.7 | **11.2** | 56.1 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.071 (1 in 14) | **0.82** | 6.8 |
|  | 🧺 washing-machine cycles (their water) | 0.019 (1 in 53) | **0.22 (1 in 5)** | 1.8 |
|  | 🛁 baths | 0.0084 (1 in 118) | **0.097 (1 in 10)** | 0.81 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
