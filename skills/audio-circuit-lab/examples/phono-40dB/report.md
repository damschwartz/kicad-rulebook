# Moving-magnet phono preamp, RIAA (two stages, passive 75 µs)

MM cartridges (2-10 mV at 1 kHz, 47 kΩ load). Stage 1 carries the 3180/318 µs shelf in its feedback, a passive RC gives 75 µs, stage 2 adds flat gain. Accurate and quiet; the split keeps stage 1 from overloading at high frequencies.

## Results (ngspice)

| | Red Robin (2520) | OPA1612-like | NE5532-like |
|---|---|---|---|
| Gain at 1 kHz | 39.9 dB | 39.9 dB | 39.9 dB |
| RIAA error 20 Hz–20 kHz | +0.01 / -0.14 dB | +0.01 / -0.10 dB | +0.01 / -0.10 dB |
| −3 dB (low, against RIAA) | below 2 Hz | below 2 Hz | below 2 Hz |
| Overload at 1 kHz (THD 1 %) | 90 mV in (25 dB over 5 mV) | 97 mV in (26 dB over 5 mV) | 92 mV in (25 dB over 5 mV) |
| Noise at the output, 20 Hz–20 kHz | -77.7 dBu | -74.5 dBu | -78.0 dBu |
| S/N re 5 mV at 1 kHz (unweighted, cartridge 600Ω + 500mH) | 73.7 dB | 70.6 dB | 74.1 dB |
| THD at 5 mV, 1 kHz | 0.00041 % (H2 -108 dB) | not modelled (behavioural model) | not modelled (behavioural model) |
| Supply current per rail | 35.5 mA (±15 V) | 7.2 mA (±15 V) | 8.0 mA (±15 V) |

![Response](response.png)

## Parts

| Ref | Value | Role | Note |
|---|---|---|---|
| C108 | 100nF | RIAA 3180 µs | film or C0G, 1-2 % |
| R112 | 31.6kΩ | RIAA 3180 µs | 1 % metal film |
| R114 | 619Ω | stage 1 gain | 1 % |
| R113 | 2.94kΩ | RIAA 318 µs | 1 % |
| C109 | 470µF | stage 1 DC gain = 1 | electrolytic |
| C111 | 10nF | RIAA 75 µs | film or C0G, 1-2 % |
| R116 | 7.5kΩ | RIAA 75 µs | 1 % |
| R214 | 1kΩ | stage 2 gain | 1 % |
| R212 | 16.2kΩ | stage 2 gain | 1 % |
| C209 | 220µF | stage 2 DC gain = 1 | electrolytic |
| R101 | 47kΩ | cartridge load |  |
| C101 | 100pF | cartridge load (plus cable) | C0G |
| C102 | 2.2µF | input coupling | film |
| R102 | 1MΩ | input bias |  |
| C210 | 22µF | output coupling | electrolytic |
| R216 | 100Ω | output |  |

## How far to trust these numbers

- Gain, frequency response, RIAA accuracy, noise, clipping and supply current come straight from the simulation and are reliable for the circuit as drawn with ideal-value parts.
- THD is meaningful for transistor-level models (Red Robin). The IC models are behavioural: they show slew limiting and clipping but not the IC's own distortion; use the maker's model for that.
- Resistors are snapped to E96 and film capacitors are the nominal values given; real tolerances move the RIAA curve (use 1 % resistors and 1-2 % capacitors, or measure and match).
- The transformer is a linear model (no core distortion or saturation at low frequency).
- Simulated, not measured. Build it and measure before relying on it.
