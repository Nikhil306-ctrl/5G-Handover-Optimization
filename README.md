# NEXUS-5G

**How does the choice of handover algorithm affect packet delivery as vehicles move between 5G cells?**

[Run the experiment](docs/setup.md) · [Architecture](#architecture) · [Measurements](docs/measurements.md) · [Raw results](results/multi-20261217-172533-160198/)

![A vehicle switches from the green serving cell to the cyan target cell at 108 km/h](docs/media/handover.gif)

*Two-cell A3 replay. The switch is slowed down to show the measured 4.070 ms interval. The vehicle and coverage graphics are illustrative.*

NEXUS-5G compares A3-RSRP and A2/A4-RSRP using ns-3.49 and 5G-LENA v5.3. A moving user receives UDP traffic while the simulator records cell changes, packet delivery and delay. The same route runs under each policy.

## What changed with three vehicles?

Both policies completed all six observed handovers. A3 delivered **12 more packets out of 45,000** overall, while A2/A4 delivered **38 more packets** for the fastest vehicle. The handover duration was the same under both policies.

| Three-cell run | A3-RSRP | A2/A4-RSRP |
|---|---:|---:|
| Received / sent | 44,467 / 45,000 | 44,455 / 45,000 |
| Packet loss | 1.184% | 1.211% |
| Combined IP throughput | 6.403 Mbps | 6.402 Mbps |
| Mean packet delay, weighted by received packets | 11.589 ms | 12.548 ms |
| Mean UE RRC handover duration | 4.070 ms | 4.070 ms |

[Per-user measurements](results/multi-20261217-172533-160198/users.csv) · [Handover timestamps](results/multi-20261217-172533-160198/events.csv)

This run used 500 m spacing and three different starting positions. It cannot isolate the effect of speed. In the [six-case pilot](datasets/pilot-e9c7a5fd43/summary.csv), A3 had lower loss in five cases. A2/A4 had lower loss in the 450 m case. More paired runs are needed to determine whether adaptive selection helps.

## Architecture

![Python launches the C++ simulation. UE traces measure handovers, FlowMonitor measures IP delivery, and sender captures feed Wireshark.](docs/media/architecture.svg)

The terminal and batch scripts generate C++ scenarios in the simulator's scratch directory. The three measurement paths answer different questions. UE traces show when the serving cell changed, FlowMonitor counts received IP packets, and Wireshark shows what the sender transmitted.

## Run a comparison

From the repository root after [setting up Ubuntu and the simulator](docs/setup.md), run

```bash
source .venv/bin/activate
python scripts/nexus_v3.py
```

Choose **3** to run both policies on the same two-cell route. For traffic and per-user statistics, run `python scripts/nexus_multi.py` separately.

![Terminal startup and saved results from the earlier threshold-53 experiment](docs/media/terminal.gif)

*Archive of the first terminal demo. Its A2/A4 threshold of 53 produced no handover. The current baseline uses 63. [See the threshold study](docs/measurements.md#threshold-study).*

## Research status

- **Measured** — two-cell timing, UDP captures, three-cell comparisons and the six-case pilot.
- **In progress** — a 200-run benchmark and a local dashboard for replay and custom experiments.
- **Planned evaluation** — use a Random Forest to select a policy before a run. Compare its held-out packet loss against each fixed policy. No ML improvement is claimed here.

**Nikhil Vijapur** · Wireless and Mobile Networks · KLE Technological University, Belagavi
