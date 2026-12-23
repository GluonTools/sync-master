<!-- footprint-ai tokens:74602003 -->
# AI footprint

💬 This repository was built with about **74.6 M tokens** of AI assistance (534,584 generated; the rest is context the assistant read, 71,512,543 of it from its cache).

| Estimate | low | central | high |
|---|---|---|---|
| ⚡ Energy | 0.37 kWh | **1.5 kWh** | 7.7 kWh |
| ☁️ CO₂e (United States grid, 2025, 384 g/kWh) | 0.14 kg | **0.59 kg** | 3 kg |
| 💧 Water | 0.48 L | **5.6 L** | 47 L |

The token counts are exact; the energy per token is an assumption (no provider publishes it), so read the range, not the central figure alone.

## What that compares to

| | Same as | low | central | high |
|---|---|---|---|---|
| ☁️ CO₂e | 🚗 km in an average petrol car | 0.83 | **3.5** | 17.5 |
|  | 🚄 km by high-speed train in France (TGV) | 61.6 | **258** | 1,294 |
|  | ✈️ one-way flights Paris–London, one passenger (≈344 km) | 0.0027 (1 in 367) | **0.011 (1 in 88)** | 0.057 (1 in 17) |
|  | 🗽 one-way flights Paris–New York, one passenger (≈5,840 km) | 0.00016 (1 in 6,071) | **0.00069 (1 in 1,452)** | 0.0035 (1 in 289) |
| ⚡ Energy | 🫖 kettles of 1 L boiled | 3.7 | **15.4** | 77.4 |
|  | 📱 smartphone charges | 19.4 | **81.1** | 407 |
|  | 🧺 washing-machine cycles (their electricity) | 0.67 | **2.8** | 14.1 |
|  | 🔌 km in an electric car | 1.9 | **8.1** | 40.5 |
| 💧 Water | 🚿 minutes under a standard shower head | 0.051 (1 in 20) | **0.59 (1 in 2)** | 4.9 |
|  | 🧺 washing-machine cycles (their water) | 0.013 (1 in 75) | **0.15 (1 in 6)** | 1.3 |
|  | 🛁 baths | 0.006 (1 in 166) | **0.07 (1 in 14)** | 0.58 (1 in 2) |

Typical values from public sources, to give a sense of scale, not a measurement: each one's source is in [equivalents.json](https://github.com/GluonTools/footprint-ai/blob/main/equivalents.json).

## How it was counted

- Counted on 2 machine(s)
- Plus 3 entries added by hand
- Energy = tokens × Wh per token (by kind: output, input, cache writes, cache reads) × the data centre's PUE; CO₂e = energy × the grid's intensity; water = cooling water + the power plants' water. Every number, its source and a worked example: [footprint-ai's method](https://github.com/GluonTools/footprint-ai#method).
- Method v2, coefficients db379fa81fe6, updated 2026-12-23
- Computed by [footprint-ai](https://github.com/GluonTools/footprint-ai) from `.footprint-ai/ledger.json` (no prompts, code or paths are kept).
