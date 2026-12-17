from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.align import Align
from rich import box
from pyfiglet import figlet_format
from pathlib import Path
import platform

console = Console()

GREEN = "#00FF88"
CYAN = "#00D9FF"
AMBER = "#FFB800"

def banner():
    console.clear()

    logo = figlet_format("NEXUS-5G", font="slant")

    console.print(Align.center(logo), style=f"bold {GREEN}")

    console.print(Align.center(
        "INTELLIGENT HANDOVER OPTIMIZATION"
    ), style=f"bold {CYAN}")

    console.print(Align.center(
        "5G CELLULAR NETWORK RESEARCH PLATFORM"
    ), style="dim white")

    console.print()

def system_info():
    table = Table(
        box=box.SIMPLE_HEAVY,
        border_style=GREEN,
        expand=True
    )

    table.add_column("SYSTEM", style=CYAN)
    table.add_column("VALUE", style=GREEN)

    table.add_row("Operating System", platform.system())
    table.add_row("Kernel", platform.release())
    table.add_row("Python", platform.python_version())
    table.add_row("Architecture", platform.machine())
    table.add_row("Simulator", "NS-3.49")
    table.add_row("Radio Module", "5G-LENA v5.3")

    console.print(Panel(
        table,
        title="[bold #00FF88] SYSTEM INFORMATION [/]",
        border_style=GREEN
    ))

def module_status():
    project = Path(__file__).resolve().parent.parent
    ns3 = Path.home() / "ns-3-dev"

    modules = {
        "NS-3 Simulator": ns3 / "ns3",
        "5G-LENA Module": ns3 / "contrib/nr",
        "Handover Source": project / "simulations/handover.cc",
        "Python Environment": project / ".venv",
        "Git Repository": project / ".git"
    }

    table = Table(box=box.SIMPLE, expand=True)

    table.add_column("MODULE", style=CYAN)
    table.add_column("STATUS", justify="right")

    for name, path in modules.items():
        status = (
            "[bold #00FF88]DETECTED[/]"
            if path.exists()
            else "[bold #FFB800]MISSING[/]"
        )
        table.add_row(name, status)

    console.print(Panel(
        table,
        title="[bold #00D9FF] MODULE STATUS [/]",
        border_style=CYAN
    ))

if __name__ == "__main__":
    banner()
    system_info()
    module_status()

    console.print(
        Align.center("NEXUS-5G  //  SYSTEM CHECK COMPLETE"),
        style=f"bold {GREEN}"
    )
