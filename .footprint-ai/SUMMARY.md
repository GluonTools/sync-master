<!-- footprint-ai tokens:100521076 -->
# AI footprint

💬 This repository was built with about **100.5 M tokens** of AI assistance (783,752 generated; the rest is context the assistant read, 96,129,773 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.52 kWh | **2.2 kWh** | 11 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.2 kg | **0.83 kg** | 4.2 kg |
| 💧 Water | 0.68 L | **7.8 L** | 65 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.2 | **4.9** | 24.5 |
|  | 🚄 km by high-speed train in France (TGV) | 87.1 | **362** | 1,812 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0039 (1 in 259) | **0.016 (1 in 62)** | 0.08 (1 in 12) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00023 (1 in 4,291) | **0.00097 (1 in 1,032)** | 0.0048 (1 in 206) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 5.2 | **21.7** | 108 |
|  | 📱 smartphone charges | 27.4 | **114** | 571 |
|  | 🧺 washing-machine cycles (their electricity) | 0.95 | **3.9** | 19.7 |
|  | 🔌 km in an electric car | 2.7 | **11.3** | 56.8 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.072 (1 in 14) | **0.82** | 6.9 |
|  | 🧺 washing-machine cycles (their water) | 0.019 (1 in 53) | **0.22 (1 in 5)** | 1.8 |
|  | 🛁 baths | 0.0085 (1 in 117) | **0.098 (1 in 10)** | 0.82 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
