![NEXUS-5G · 5G handover experiments with ns-3.49 and 5G-LENA v5.3](docs/media/nexus.svg)

[Open the lab](#dashboard) · [Benchmark](#benchmark) · [Architecture](#architecture) · [Setup](docs/setup.md) · [Measurements](docs/measurements.md)

**A3 delivered 28,237 more packets than A2/A4 across 100 matched trials.** A3 had lower loss in 94 trials. Could a model predict the six exceptions? Our Random Forest chose A3 every time in validation, so it matched the best fixed policy.

![A vehicle switches from the green serving cell to the cyan target cell at 108 km/h](docs/media/handover.gif)

*Two-cell A3 replay. The switch is slowed down to show the measured 4.070 ms interval. The vehicle and coverage graphics are illustrative.*

## Dashboard

![V4.1 replay at 7.9 seconds. Two vehicles have switched to cell 2 and one remains on cell 1.](docs/media/replay.png)

At **7.9 seconds**, UE 6 is still on Cell 1. Its dotted line previews the switch that starts at **8.928 seconds**. The cards below the replay summarize the full run. [Inspect the recorded events](results/multi-20261217-172533-160198/events.csv).

From the configured Ubuntu environment, start [Dashboard V4.1](dashboard/nexus_v41.py) from the repository root.

```bash
source .venv/bin/activate
python dashboard/nexus_v41.py
```

Open [localhost:8765](http://localhost:8765) and keep the terminal running.

- **Demo** replays saved handovers. Solid lines show the serving cell. Dotted lines preview a recorded switch up to two seconds ahead.
- **Simulation** runs ns-3 with custom towers, speeds, spacing and UDP load. Choose **Compare both** to test both policies on the same route.
- **Research** compares loss, delay and throughput. Expand individual vehicle results or click an event to inspect it in Demo.

<details>
<summary>View the Research screen and enable ML recommendations</summary>

![Research screen showing the selected run and the separate 200-run reference benchmark](docs/media/study.png)

For ML recommendations, install pandas, numpy, scikit-learn and joblib, run `python scripts/nexus_train.py` on the included benchmark, then launch the dashboard with `--model` followed by the path to your locally trained `selector.joblib`. Use **ML preset** to load compatible settings. Only load trusted models.

</details>

## Benchmark

Each of 50 mobility and traffic configurations ran with two random runs. Within each pair, the route, traffic settings and random run number stayed the same. Only the handover policy changed.

![100 pairs ranked by packet loss difference. Six favour A2/A4 and 94 favour A3.](docs/media/pairs.svg)

Each bar represents one pair, ordered by the difference in loss. Positive values favour A3. In all six configurations where A2/A4 won once, A3 won the other repeat.

### How traffic load affected delivery

![Mean loss at 1 ms was 4.516% for A3 and 5.063% for A2/A4. At 2 ms it was 0.429% and 0.590%.](docs/media/load.svg)

Both policies recorded higher mean loss in the 1 ms group. These groups also differ in scenario settings, so their averages alone cannot isolate the effect of traffic load.

### Can ML improve policy selection?

| Policy | Mean loss across trials | Total packets lost |
|---|---:|---:|
| A3-RSRP | **2.4723%** | **212,857** |
| A2/A4-RSRP | 2.8264% | 241,094 |
| Random Forest selector | **2.4723%** | **212,857** |

The Random Forest used speed, tower spacing, starting position shift and UDP interval to choose one policy before each run. We kept both repeats of each configuration together in five-fold validation. The model chose A3 in every held-out trial, matching the best fixed policy. **We measured no additional reduction in loss from ML.**

[Paired trials](datasets/benchmark200-928d156960/pairs.csv) · [Validation results](results/ml-20261217-181818-194997/comparison.csv) · [Predictions](results/ml-20261217-181818-194997/predictions.csv)

Mean loss weights each trial equally. Total lost packets give more weight to trials that sent more traffic. Both metrics cover the entire traffic window, including periods between handovers.

<details>
<summary>Explore the three-vehicle example and per-user measurements</summary>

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

This run used 500 m spacing and three different starting positions. It cannot isolate the effect of speed. In the [six-case pilot](datasets/pilot-e9c7a5fd43/summary.csv), A3 had lower loss in five cases. A2/A4 had lower loss in the 450 m case. The larger benchmark above evaluates whether that advantage was predictable.

</details>

## Architecture

![Experiment workflow from configuration to simulation, packet measurement and evaluation](docs/media/workflow.svg)

The terminal and batch scripts generate C++ scenarios in the simulator's scratch directory. The three measurement paths answer different questions. UE traces show when the serving cell changed, FlowMonitor counts received IP packets, and Wireshark shows what the sender transmitted.

[Detailed architecture](docs/media/architecture.svg) · [Threshold sweep](docs/measurements.md#threshold-study) · [Wireshark graphs](results/wireshark/)

<details>
<summary>Run the terminal comparison and see the original recording</summary>

## Run a comparison

From the repository root after [setting up Ubuntu and the simulator](docs/setup.md), run

```bash
source .venv/bin/activate
python scripts/nexus_v3.py
```

Choose **3** to run both policies on the same two-cell route. For traffic and per-user statistics, run `python scripts/nexus_multi.py` separately.

![Terminal startup and saved results from the earlier threshold-53 experiment](docs/media/terminal.gif)

*Archive of the first terminal demo. Its A2/A4 threshold of 53 produced no handover. The current baseline uses 63. [See the threshold study](docs/measurements.md#threshold-study).*

</details>

---

**Nikhil Vijapur** · Wireless and Mobile Networks · KLE Technological University, Belagavi
