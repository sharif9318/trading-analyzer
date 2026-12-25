"""Check the installed Trading Analyzer lab. Requires Python 3.9 or later."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

LAB = Path(__file__).resolve().parent
REPO = LAB.parent
# SHA-256 of concatenated binary SHA-256 digests, in the listed order.
SNAPSHOT = [
    ("Inputs", "EURUSD_recall/inputs",
     "EURUSD_H1_bars.csv EURUSD_M15_bars.csv mt5_46.csv previous_decisions.csv signal_audit.csv targets46.csv",
     "19113001a4feb4c161f737e628a5f0a376ab1934afa1dc2b73089663122e14bd"),
    ("Results", "EURUSD_recall/results",
     "all_2025.csv all_2026.csv calibration.csv cases_46.csv exits.csv filters.csv followthrough.csv "
     "followthrough.json hindsight_curve.csv month_bootstrap.csv move_forecast.csv policies.json shuffled_targets.csv",
     "40e0b91f3f74e5ed46e761217067a986dc3e53fa5f3fcbe817998850d9611315"),
    ("Dashboard and MT5 scripts", ".",
     "EURUSD_recall/CheckEURUSDSkipped107.mq5 EURUSD_recall/CheckEURUSDTargets46.mq5 "
     "TradingAnalyzer.html app.js build.py coverage.js demo.js engine.js monitor.py shell.html "
     "style.css test-demo.cjs test-replay.cjs test_monitor.py",
     "7af6dd306103ffd0930b8d12376404714dedefecff5a5958471ca35a24febbd0"),
]


def check_files():
    missing = []
    for label, folder, names, expected in SNAPSHOT:
        digest = sha256()
        for name in names.split():
            path = LAB / folder / name
            try:
                if path.resolve() != path or not path.is_file() or path.stat().st_size > 32 * 1024**2:
                    raise ValueError()
                digest.update(sha256(path.read_bytes()).digest())
            except (OSError, RuntimeError, ValueError):
                missing.append(path.relative_to(LAB))
        state = "intact" if digest.hexdigest() == expected else "differs from the original bundle"
        print(f"{label} ({len(names.split())} files)  {state}")
    for path in missing:
        print("Missing or unsafe file ", path)
    return not missing


def run(*args, tests=False):
    # Ignore development hooks such as NODE_OPTIONS and NODE_V8_COVERAGE.
    env = dict(PATH=os.environ.get("PATH", os.defpath), GIT_OPTIONAL_LOCKS="0",
               GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", TMPDIR="/tmp")
    try:
        proc = subprocess.run(args, cwd=LAB if tests else REPO, env=env, capture_output=True,
                              timeout=60 if tests else 5, stdin=subprocess.DEVNULL)
        if tests:
            return proc.returncode == 0
        return proc.stdout.decode("ascii", "replace").strip() if proc.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return False if tests else ""


def metadata(path):
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size < 1024**2:
            obj = json.loads(path.read_bytes())
            if isinstance(obj, dict):
                return obj
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def tools():
    print("Python ", platform.python_version())
    node = run("node", "--version")
    print("Node   ", node if re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", node) else "unavailable")
    package = metadata(REPO / "package.json")
    pin = re.fullmatch(r"(pnpm|npm|yarn)@(\d+\.\d+\.\d+)(?:\+sha\d+\.[a-f0-9]+)?",
                       str(package.get("packageManager", "")))
    print("Repo package manager ", pin[1] + "@" + pin[2] if pin else "pin unavailable")
    # Never invoke pnpm. Its launcher may fetch the pinned version.
    executable = shutil.which("pnpm")
    installed = "found on PATH, version unknown (possible shim)" if executable else "unavailable"
    if executable:
        binary = Path(executable).resolve()
        if binary.parent.name == "bin":
            pkg = metadata(binary.parent.parent / "package.json")
            version = str(pkg.get("version", ""))
            if pkg.get("name") == "pnpm" and re.fullmatch(r"\d+\.\d+\.\d+", version):
                installed = version
                if pin and pin[1] == "pnpm":
                    installed += " (matches pin)" if pin[2] == version else " (differs from pin)"
    print("pnpm   ", installed)
    print("AGENTS.md ", "present" if (REPO / "AGENTS.md").is_file() else "absent")
    if (REPO / ".git").exists():
        branch = run("git", "symbolic-ref", "--short", "-q", "HEAD")
        head = run("git", "rev-parse", "--verify", "HEAD")
        if branch and branch not in ("main", "master", "develop", "recovery/restored-storage-fix"):
            branch = "custom branch (name hidden)"
        print("Git ", branch or "detached or unavailable", head[:12] if re.fullmatch("[a-f0-9]{40,64}", head) else "no verified HEAD")
    else:
        print("Git  no repository metadata")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true", help="Run lab tests with synthetic files and mock loopback servers.")
    args = parser.parse_args()
    tools()
    complete = check_files()
    if not args.test:
        print("From the repository root, run  python3 -B trading-lab/doctor.py --test")
        return 0 if complete else 1
    if not complete:
        print("Restore the missing or unsafe files before running tests.")
        return 1
    py = run(sys.executable, "-I", "-S", "-B", "-c",
             "import runpy, sys; sys.path.append('.'); runpy.run_path('test_monitor.py', run_name='__main__')", tests=True)
    js = run("node", "--test", "test-demo.cjs", "test-replay.cjs", tests=True)
    print("Python monitor tests ", "PASS" if py else "FAIL")
    print("Node dashboard tests ", "PASS" if js else "FAIL")
    if not (py and js):
        print("For details, run python3 -B test_monitor.py and node --test test-demo.cjs test-replay.cjs inside trading-lab.")
    return 0 if py and js else 1


if __name__ == "__main__":
    sys.exit(main())
