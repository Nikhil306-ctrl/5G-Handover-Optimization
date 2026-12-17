# Reading the handover results

[Overview](../README.md) · [Setup](setup.md)

## What the simulator measures

The baseline uses 2.8 GHz, 10 MHz bandwidth, Friis propagation, isotropic antennas, ideal RRC and a simulated EPC. Results describe this model. Field measurements, standalone 5G core performance and application interruption time require separate experiments.

| Measurement | Calculation | Interpretation |
|---|---|---|
| Trigger time | Timestamp of the UE handover start trace | When a switch starts |
| Handover duration | End OK minus matching start for the same IMSI | Time spent completing a successful RRC switch |
| Packet loss | 100 × (sent − received) / sent | Packets absent at the observation cutoff |
| IP throughput | 8 × received IP bytes / active sending time | Sum the flows for combined Mbps after dividing by one million |
| Mean packet delay | Sum of packet delays / received count | Weight each flow mean by received count |
| Mean jitter | Sum of delay variation / successive received packet pairs | Weight each flow by max(received − 1, 0) |

A switch with no completion has no observed duration. Zero attempts cannot establish a failure rate. Packet losses across the whole run cannot all be attributed to handover.

## Threshold study

A3 uses 1.5 dB hysteresis and a 128 ms time to trigger. A2/A4 uses a serving threshold and a neighbour offset of one quantized step. Threshold values are RSRP indices, not dBm.

| Threshold index | First start (s) | Completed |
|---:|---:|---:|
| 46 | — | 0 |
| 53 | — | 0 |
| 63 | 8.760 | 1 |
| 73 | 8.800 | 1 |
| 83 | 8.600 | 1 |
| 93 | 8.600 | 1 |

The experiment used 63 as the lowest **tested** value with a completed handover. It does not establish a global optimum. On this route A3 started at 8.928 s. A2/A4 began 168 ms earlier at threshold 63, while both completed the switch in approximately 4.070 ms.

[Threshold CSV](../results/threshold-20261217-165018/threshold_results.csv)

## Why the Wireshark graph is flat

The remote host sends a 512-byte UDP payload every 2 ms. At the sender, each captured frame contains 542 bytes including headers. Fifty frames per 100 ms give 216,800 bits per interval or 2.168 Mbps. The receiver's IP throughput uses delivered IP bytes, so the numbers differ.

Both single-user runs delivered 6,496 of 6,500 packets. Use [FlowMonitor results](../results/udp-20261217-170941-128201/traffic.csv) for delivery and the [A3](../results/wireshark/A3_Traffic_Graph.png) and [A2/A4](../results/wireshark/A2_A4_Traffic_Graph.png) graphs for sender traffic.

## Policy selection study

The 200 completed runs form 100 matched policy pairs across 50 configurations and two random runs per configuration. Each pair uses the same mobility and traffic settings. The three user rows within a run share a policy and network conditions.

The Random Forest estimated the packet loss difference (A2/A4 minus A3) using speed, spacing, starting shift and UDP interval. A nonnegative estimate selected A3. The selector chose one network-wide policy before each run. The selected handover algorithm made individual cell decisions.

Both repeats stayed in the same validation fold. In the six configurations where A2/A4 won once, A3 won the other repeat. The model selected A3 in all 100 held-out trials. Mean loss was 2.472289% for both the selector and fixed A3, versus 2.826367% for fixed A2/A4. The mean gives each trial equal weight. Packet totals give larger traffic loads more influence.

[Paired results](../datasets/benchmark200-928d156960/pairs.csv) · [Evaluation code](../scripts/nexus_train.py)
