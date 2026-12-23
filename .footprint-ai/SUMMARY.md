<!-- footprint-ai tokens:72737825 -->
# AI footprint

💬 This repository was built with about **72.7 M tokens** of AI assistance (496,270 generated; the rest is context the assistant read, 69,907,492 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.34 kWh | **1.4 kWh** | 7.3 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.13 kg | **0.55 kg** | 2.8 kg |
| 💧 Water | 0.45 L | **5.2 L** | 44 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.78 | **3.3** | 16.6 |
|  | 🚄 km by high-speed train in France (TGV) | 57.4 | **241** | 1,223 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0025 (1 in 394) | **0.011 (1 in 94)** | 0.054 (1 in 18) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00015 (1 in 6,515) | **0.00064 (1 in 1,554)** | 0.0033 (1 in 306) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 3.4 | **14.4** | 73.2 |
|  | 📱 smartphone charges | 18.1 | **75.8** | 385 |
|  | 🧺 washing-machine cycles (their electricity) | 0.62 (1 in 2) | **2.6** | 13.3 |
|  | 🔌 km in an electric car | 1.8 | **7.5** | 38.3 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.047 (1 in 21) | **0.55 (1 in 2)** | 4.6 |
|  | 🧺 washing-machine cycles (their water) | 0.012 (1 in 80) | **0.14 (1 in 7)** | 1.2 |
|  | 🛁 baths | 0.0056 (1 in 178) | **0.065 (1 in 15)** | 0.55 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-23
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
