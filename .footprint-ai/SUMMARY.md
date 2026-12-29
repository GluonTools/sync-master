<!-- footprint-ai tokens:105605591 -->
# AI footprint

💬 This repository was built with about **105.6 M tokens** of AI assistance (822,313 generated; the rest is context the assistant read, 100,767,543 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.56 kWh | **2.3 kWh** | 12 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.22 kg | **0.9 kg** | 4.4 kg |
| 💧 Water | 0.74 L | **8.5 L** | 69 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.3 | **5.3** | 26.1 |
|  | 🚄 km by high-speed train in France (TGV) | 94.0 | **391** | 1,930 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0042 (1 in 240) | **0.017 (1 in 58)** | 0.085 (1 in 12) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00025 (1 in 3,976) | **0.001 (1 in 956)** | 0.0052 (1 in 194) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 5.6 | **23.4** | 115 |
|  | 📱 smartphone charges | 29.6 | **123** | 608 |
|  | 🧺 washing-machine cycles (their electricity) | 1.0 | **4.3** | 21.0 |
|  | 🔌 km in an electric car | 2.9 | **12.3** | 60.5 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.078 (1 in 13) | **0.89** | 7.3 |
|  | 🧺 washing-machine cycles (their water) | 0.02 (1 in 49) | **0.23 (1 in 4)** | 1.9 |
|  | 🛁 baths | 0.0092 (1 in 109) | **0.11 (1 in 9)** | 0.87 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-29
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
