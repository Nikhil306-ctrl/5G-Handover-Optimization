import subprocess
import csv
import re
from pathlib import Path
from datetime import datetime
from nexus import generate

root = Path.cwd()
ns = Path.home() / "ns-3-dev"

source = generate(
    (root / "simulations/handover.cc").read_text()
)

assert source.count("UintegerValue(63)") == 1
assert source.count("cli.Parse(argc, argv);") == 1

source = source.replace(
    "UintegerValue(63)",
    "UintegerValue(threshold)"
)

source = source.replace(
    "cli.Parse(argc, argv);",
    '''
    uint32_t threshold = 53;
    cli.AddValue("threshold", "A2 threshold", threshold);
    cli.Parse(argc, argv);
    '''
)

target = ns / "scratch/nexus-threshold.cc"
target.write_text(source)

output = root / "results" / (
    "threshold-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
output.mkdir(parents=True)

print("\nNEXUS-5G | THRESHOLD ANALYSIS\n")

subprocess.run(
    ["./ns3", "build", "nexus-threshold", "-j", "1"],
    cwd=ns, check=True
)

with open(output / "threshold_results.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow([
        "Threshold", "Starts", "Completed",
        "First_Start_s", "Mean_Delay_ms"
    ])

    for threshold in [46, 53, 63, 73, 83, 93]:

        print(f"\nTesting threshold {threshold}...",
              flush=True)

        result = subprocess.run(
            ["./ns3", "run",
             f"nexus-threshold --a2=1 --threshold={threshold}",
             "--no-build"],
            cwd=ns, capture_output=True, text=True
        )

        text = result.stdout + result.stderr
        (output / f"threshold_{threshold}.log").write_text(text)

        if result.returncode != 0:
            print(text[-1500:])
            raise SystemExit("Simulation failed")

        starts = re.findall(r"@start (\d+)", text)
        delays = [
            float(x) for x in
            re.findall(r"Handover Delay: ([\d.eE+-]+)", text)
        ]

        first = round(int(starts[0])/1e9, 6) if starts else ""
        mean = round(sum(delays)/len(delays), 6) if delays else ""

        writer.writerow([
            threshold, len(starts), len(delays), first, mean
        ])
        f.flush()

        print(f"Starts: {len(starts)}")
        print(f"Completed: {len(delays)}")
        print(f"Delay: {mean} ms" if delays else "Delay: N/A")

print("\nTHRESHOLD ANALYSIS COMPLETE")
print((output / "threshold_results.csv").read_text())
print("Saved:", output)
