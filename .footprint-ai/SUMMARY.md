<!-- footprint-ai tokens:113021844 -->
# AI footprint

💬 This repository was built with about **113 M tokens** of AI assistance (929,961 generated; the rest is context the assistant read, 107,629,002 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.62 kWh | **2.6 kWh** | 13 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.24 kg | **0.99 kg** | 4.9 kg |
| 💧 Water | 0.82 L | **9.3 L** | 76 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.4 | **5.9** | 28.7 |
|  | 🚄 km by high-speed train in France (TGV) | 104 | **432** | 2,123 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0046 (1 in 217) | **0.019 (1 in 52)** | 0.094 (1 in 11) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00028 (1 in 3,585) | **0.0012 (1 in 865)** | 0.0057 (1 in 176) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 6.2 | **25.9** | 127 |
|  | 📱 smartphone charges | 32.8 | **136** | 669 |
|  | 🧺 washing-machine cycles (their electricity) | 1.1 | **4.7** | 23.1 |
|  | 🔌 km in an electric car | 3.3 | **13.5** | 66.5 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.086 (1 in 12) | **0.98** | 8.0 |
|  | 🧺 washing-machine cycles (their water) | 0.023 (1 in 44) | **0.26 (1 in 4)** | 2.1 |
|  | 🛁 baths | 0.01 (1 in 98) | **0.12 (1 in 9)** | 0.96 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-30
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
