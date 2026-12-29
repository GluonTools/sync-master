<!-- footprint-ai tokens:108070508 -->
# AI footprint

💬 This repository was built with about **108.1 M tokens** of AI assistance (872,108 generated; the rest is context the assistant read, 103,056,879 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.58 kWh | **2.4 kWh** | 12 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.22 kg | **0.93 kg** | 4.6 kg |
| 💧 Water | 0.77 L | **8.8 L** | 72 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.3 | **5.5** | 27.1 |
|  | 🚄 km by high-speed train in France (TGV) | 97.7 | **406** | 2,002 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0043 (1 in 231) | **0.018 (1 in 56)** | 0.089 (1 in 11) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00026 (1 in 3,827) | **0.0011 (1 in 922)** | 0.0054 (1 in 187) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 5.8 | **24.3** | 120 |
|  | 📱 smartphone charges | 30.8 | **128** | 630 |
|  | 🧺 washing-machine cycles (their electricity) | 1.1 | **4.4** | 21.8 |
|  | 🔌 km in an electric car | 3.1 | **12.7** | 62.7 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.081 (1 in 12) | **0.92** | 7.6 |
|  | 🧺 washing-machine cycles (their water) | 0.021 (1 in 47) | **0.24 (1 in 4)** | 2.0 |
|  | 🛁 baths | 0.0096 (1 in 105) | **0.11 (1 in 9)** | 0.9 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-29
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
