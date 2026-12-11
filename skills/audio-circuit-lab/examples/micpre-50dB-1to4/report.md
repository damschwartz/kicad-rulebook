# Transformer-coupled mic preamp (1:n input transformer + non-inverting gain stage, 2520 style)

Dynamic and condenser mics (phantom power through 6.81 kΩ). The transformer gives noiseless voltage gain and galvanic isolation; the amp adds the rest. The classic console channel with a 2520 module. A discrete op-amp keeps 20 kHz up to about 40 dB in one stage: above that, a higher ratio or a second stage.

## Results (ngspice)

| | Red Robin (2520) | OPA1612-like | NE5532-like |
|---|---|---|---|
| Gain at 1 kHz | 49.8 dB | 49.9 dB | 49.9 dB |
| Bandwidth (−3 dB) | 3.0 Hz – 53 kHz | 3.0 Hz – 189 kHz | 3.0 Hz – 150 kHz |
| Flatness 20 Hz–20 kHz | +0.00 / -0.71 dB | +0.12 / -0.09 dB | -0.00 / -0.09 dB |
| EIN, 150Ω source, 20 Hz–20 kHz | -127.1 dBu (NF 3.7 dB) | -126.5 dBu (NF 4.4 dB) | -126.2 dBu (NF 4.6 dB) |
| THD at +4 dBu out, 1 kHz | 0.0054 % (H2 -85, H3 -125 dB) | not modelled (behavioural model) | not modelled (behavioural model) |
| Max output at 1 kHz (THD 1 %) | +22.2 dBu | +22.1 dBu | +21.4 dBu |
| Supply current per rail | 17.7 mA (±15 V) | 3.6 mA (±15 V) | 4.0 mA (±15 V) |

![Response](response.png)

## Parts

| Ref | Value | Role | Note |
|---|---|---|---|
| R5 | 10kΩ | gain (feedback) | 1 % |
| R6 | 110Ω | gain (to ground) | 1 %; a switch in a real build |
| C3 | 1mF | DC gain = 1 | electrolytic |
| T1 | 1:4 | input transformer 1:n | Lp 10H, linear model |
| R3 | 22kΩ | secondary termination | sets HF damping with the transformer |
| R1, R2 | 6.81kΩ | phantom feed | 0.1 % matched for CMRR |
| C4 | 47µF | output coupling | electrolytic |
| R7 | 47Ω | output |  |

## How far to trust these numbers

- Gain, frequency response, RIAA accuracy, noise, clipping and supply current come straight from the simulation and are reliable for the circuit as drawn with ideal-value parts.
- THD is meaningful for transistor-level models (Red Robin). The IC models are behavioural: they show slew limiting and clipping but not the IC's own distortion; use the maker's model for that.
- Resistors are snapped to E96 and film capacitors are the nominal values given; real tolerances move the RIAA curve (use 1 % resistors and 1-2 % capacitors, or measure and match).
- The transformer is a linear model (no core distortion or saturation at low frequency).
- Simulated, not measured. Build it and measure before relying on it.
