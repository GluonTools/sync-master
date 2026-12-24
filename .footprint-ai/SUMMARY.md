<!-- footprint-ai tokens:86958210 -->
# AI footprint

💬 This repository was built with about **87 M tokens** of AI assistance (657,375 generated; the rest is context the assistant read, 83,295,351 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.44 kWh | **1.8 kWh** | 9.2 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.17 kg | **0.7 kg** | 3.5 kg |
| 💧 Water | 0.57 L | **6.6 L** | 55 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.99 | **4.1** | 20.8 |
|  | 🚄 km by high-speed train in France (TGV) | 73.3 | **305** | 1,537 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0032 (1 in 308) | **0.014 (1 in 74)** | 0.068 (1 in 15) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.0002 (1 in 5,098) | **0.00082 (1 in 1,224)** | 0.0041 (1 in 243) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 4.4 | **18.3** | 92.0 |
|  | 📱 smartphone charges | 23.1 | **96.2** | 484 |
|  | 🧺 washing-machine cycles (their electricity) | 0.8 | **3.3** | 16.7 |
|  | 🔌 km in an electric car | 2.3 | **9.6** | 48.2 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.06 (1 in 17) | **0.69** | 5.8 |
|  | 🧺 washing-machine cycles (their water) | 0.016 (1 in 63) | **0.18 (1 in 5)** | 1.5 |
|  | 🛁 baths | 0.0072 (1 in 139) | **0.082 (1 in 12)** | 0.69 |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-24
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
