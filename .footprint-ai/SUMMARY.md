<!-- footprint-ai tokens:76345371 -->
# AI footprint

💬 This repository was built with about **76.3 M tokens** of AI assistance (549,183 generated; the rest is context the assistant read, 73,187,327 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.38 kWh | **1.6 kWh** | 7.9 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.15 kg | **0.61 kg** | 3 kg |
| 💧 Water | 0.49 L | **5.7 L** | 48 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.85 | **3.6** | 17.9 |
|  | 🚄 km by high-speed train in France (TGV) | 63.0 | **264** | 1,325 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0028 (1 in 359) | **0.012 (1 in 86)** | 0.059 (1 in 17) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00017 (1 in 5,931) | **0.0007 (1 in 1,419)** | 0.0035 (1 in 282) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 3.8 | **15.8** | 79.3 |
|  | 📱 smartphone charges | 19.9 | **83.0** | 417 |
|  | 🧺 washing-machine cycles (their electricity) | 0.69 | **2.9** | 14.4 |
|  | 🔌 km in an electric car | 2.0 | **8.3** | 41.5 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.052 (1 in 19) | **0.6 (1 in 2)** | 5.0 |
|  | 🧺 washing-machine cycles (their water) | 0.014 (1 in 73) | **0.16 (1 in 6)** | 1.3 |
|  | 🛁 baths | 0.0062 (1 in 162) | **0.071 (1 in 14)** | 0.6 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-23
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
