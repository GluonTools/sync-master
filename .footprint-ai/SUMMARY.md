<!-- footprint-ai tokens:77400805 -->
# AI footprint

💬 This repository was built with about **77.4 M tokens** of AI assistance (570,090 generated; the rest is context the assistant read, 74,162,680 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.39 kWh | **1.6 kWh** | 8.1 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.15 kg | **0.62 kg** | 3.1 kg |
| 💧 Water | 0.51 L | **5.8 L** | 49 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.87 | **3.7** | 18.3 |
|  | 🚄 km by high-speed train in France (TGV) | 64.7 | **270** | 1,356 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0029 (1 in 350) | **0.012 (1 in 84)** | 0.06 (1 in 17) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00017 (1 in 5,783) | **0.00072 (1 in 1,386)** | 0.0036 (1 in 276) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 3.9 | **16.1** | 81.1 |
|  | 📱 smartphone charges | 20.4 | **85.0** | 427 |
|  | 🧺 washing-machine cycles (their electricity) | 0.7 | **2.9** | 14.8 |
|  | 🔌 km in an electric car | 2.0 | **8.5** | 42.5 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.053 (1 in 19) | **0.61 (1 in 2)** | 5.1 |
|  | 🧺 washing-machine cycles (their water) | 0.014 (1 in 71) | **0.16 (1 in 6)** | 1.4 |
|  | 🛁 baths | 0.0063 (1 in 158) | **0.073 (1 in 14)** | 0.61 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-23
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
