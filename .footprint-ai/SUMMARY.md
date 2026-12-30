<!-- footprint-ai tokens:120496469 -->
# AI footprint

💬 This repository was built with about **120.5 M tokens** of AI assistance (1,026,490 generated; the rest is context the assistant read, 114,827,964 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.67 kWh | **2.8 kWh** | 14 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.26 kg | **1.1 kg** | 5.2 kg |
| 💧 Water | 0.87 L | **9.9 L** | 82 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 1.5 | **6.2** | 30.8 |
|  | 🚄 km by high-speed train in France (TGV) | 111 | **460** | 2,277 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0049 (1 in 203) | **0.02 (1 in 49)** | 0.1 (1 in 10) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.0003 (1 in 3,364) | **0.0012 (1 in 814)** | 0.0061 (1 in 164) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 6.7 | **27.5** | 136 |
|  | 📱 smartphone charges | 35.0 | **145** | 717 |
|  | 🧺 washing-machine cycles (their electricity) | 1.2 | **5.0** | 24.8 |
|  | 🔌 km in an electric car | 3.5 | **14.4** | 71.3 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.092 (1 in 11) | **1.0** | 8.6 |
|  | 🧺 washing-machine cycles (their water) | 0.024 (1 in 41) | **0.28 (1 in 4)** | 2.3 |
|  | 🛁 baths | 0.011 (1 in 92) | **0.12 (1 in 8)** | 1.0 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-30
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
