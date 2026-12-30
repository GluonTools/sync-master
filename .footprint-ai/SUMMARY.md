<!-- footprint-ai tokens:124957043 -->
# AI footprint

💬 This repository was built with about **125 M tokens** of AI assistance (1,082,309 generated; the rest is context the assistant read, 118,972,335 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.7 kWh | **2.9 kWh** | 14 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.27 kg | **1.1 kg** | 5.5 kg |
| 💧 Water | 0.92 L | **10 L** | 86 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.6 | **6.5** | 32.3 |
|  | 🚄 km by high-speed train in France (TGV) | 117 | **483** | 2,385 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0052 (1 in 193) | **0.021 (1 in 47)** | 0.11 (1 in 9) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00031 (1 in 3,198) | **0.0013 (1 in 774)** | 0.0064 (1 in 157) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 7.0 | **28.9** | 143 |
|  | 📱 smartphone charges | 36.8 | **152** | 751 |
|  | 🧺 washing-machine cycles (their electricity) | 1.3 | **5.3** | 25.9 |
|  | 🔌 km in an electric car | 3.7 | **15.1** | 74.7 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.096 (1 in 10) | **1.1** | 9.0 |
|  | 🧺 washing-machine cycles (their water) | 0.025 (1 in 39) | **0.29 (1 in 3)** | 2.4 |
|  | 🛁 baths | 0.011 (1 in 87) | **0.13 (1 in 8)** | 1.1 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-30
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
