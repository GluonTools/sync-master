<!-- footprint-ai tokens:75626755 -->
# AI footprint

💬 This repository was built with about **75.6 M tokens** of AI assistance (544,408 generated; the rest is context the assistant read, 72,508,477 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.37 kWh | **1.6 kWh** | 7.8 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.14 kg | **0.6 kg** | 3 kg |
| 💧 Water | 0.49 L | **5.6 L** | 47 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.84 | **3.5** | 17.7 |
|  | 🚄 km by high-speed train in France (TGV) | 62.3 | **261** | 1,311 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0028 (1 in 363) | **0.012 (1 in 87)** | 0.058 (1 in 17) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00017 (1 in 5,997) | **0.0007 (1 in 1,435)** | 0.0035 (1 in 285) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 3.7 | **15.6** | 78.5 |
|  | 📱 smartphone charges | 19.6 | **82.1** | 413 |
|  | 🧺 washing-machine cycles (their electricity) | 0.68 | **2.8** | 14.3 |
|  | 🔌 km in an electric car | 2.0 | **8.2** | 41.1 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.051 (1 in 19) | **0.59 (1 in 2)** | 5.0 |
|  | 🧺 washing-machine cycles (their water) | 0.014 (1 in 74) | **0.16 (1 in 6)** | 1.3 |
|  | 🛁 baths | 0.0061 (1 in 164) | **0.07 (1 in 14)** | 0.59 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-23
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
