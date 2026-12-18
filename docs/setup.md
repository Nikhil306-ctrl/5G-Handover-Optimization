# Reproduce the experiments

[Overview](../README.md) · [Measurement definitions](measurements.md)

The reference system runs Ubuntu 24.04 under WSL 2, Python 3.12, ns-3.49 and 5G-LENA v5.3. Keep the project and simulator in separate directories under your Linux home. The scripts expect the simulator at `~/ns-3-dev`.

## Existing installation

If both repositories and the virtual environment already exist, skip the installation. Open Ubuntu and run

```bash
cd ~/5G-Handover-Optimization
source .venv/bin/activate
python scripts/nexus_v3.py
```

Choose **3** for both policies, **L** for saved results or **Q** to exit. The launcher imports `scripts/nexus.py`. Keep both files together.

## Replay recorded results without building ns-3

On Linux or Ubuntu under WSL 2, a saved-data replay requires only Python 3 and a clone of the project. See the [dashboard quick start](../README.md#replay-the-included-results-no-simulator-build-required). Only build the simulator below if you intend to execute new simulations.

## New installation

Clone the public repository. Skip any clone that is already present.

```bash
cd ~
sudo apt update
sudo apt install -y build-essential cmake ninja-build git pkg-config python3 python3-pip python3-venv libsqlite3-dev libeigen3-dev libgsl-dev libxml2-dev
git clone https://github.com/Nikhil306-ctrl/5G-Handover-Optimization.git
git clone --depth 1 --branch ns-3.49 https://gitlab.com/nsnam/ns-3-dev.git ns-3-dev
cd ~/ns-3-dev
git clone --depth 1 --branch 5g-lena-v5.3.y https://gitlab.com/cttc-lena/nr.git contrib/nr
./ns3 configure --enable-examples --disable-tests --build-profile=release
./ns3 build nr -j 1
./ns3 build cttc-nr-demo -j 1
./ns3 run cttc-nr-demo --no-build
```

Check that `nr` appears in the configured modules and that the demo prints UDP flow statistics. Record the exact revisions for your report because the NR maintenance branch can change.

```bash
git -C ~/ns-3-dev rev-parse HEAD
git -C ~/ns-3-dev/contrib/nr rev-parse HEAD
cd ~/5G-Handover-Optimization
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/nexus_v3.py
```

## Choose a workload

Run one command at a time from the project root. The first scratch build can compile additional modules. Avoid overlapping builds in the same ns-3 directory.

| Command | Purpose | Inspect |
|---|---|---|
| `python scripts/nexus_v3.py` | Two-cell timing | Timestamped directory under `results/` |
| `python scripts/threshold_test.py` | Sweep six A2 thresholds | `threshold_results.csv` |
| `python scripts/nexus_traffic.py` | Downlink UDP and sender captures | `traffic.csv` and two PCAPs |
| `python scripts/nexus_multi.py` | Three cells and three vehicles | `users.csv` and `events.csv` |
| `python scripts/nexus_dataset.py` | Six matched pairs | `datasets/pilot-*/summary.csv` |

For Wireshark, open a saved PCAP and filter with `udp.dstport == 9000`. In Statistics → I/O Graphs enable only the filtered row, select Bits, set 100 ms intervals and leave averaging off. Expect around 216,800 bits per full interval.

## Troubleshooting

- **No handover recorded** — inspect starts and completions separately. An empty delay means unavailable. Check the route and threshold before changing the configuration.
- **Build stopped during linking** — stop duplicate builds, let the remaining process finish, then rerun the affected launcher. Reuse the existing build directory.
- **Source marker missing** — the Python generators transform the C++ template by matching source text. Check local changes with `git diff -- simulations/handover.cc scripts/` before editing generated scratch files.
- **Local dashboard** — follow the [V4.1 instructions](../README.md#dashboard). Keep the terminal open.
