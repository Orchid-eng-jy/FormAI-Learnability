"""ESBMC invocation and stderr/stdout reason classification for FormAI UNKNOWN samples."""

from __future__ import annotations

import re
import subprocess
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools" / "esbmc"
ESBMC_WIN_URL = (
    "https://github.com/esbmc/esbmc/releases/download/v8.3/release-windows-latest.zip"
)
ESBMC_ARGS = [
    "--overflow",
    "--memory-leak-check",
    "--timeout",
    "30",
    "--unwind",
    "1",
    "--multi-property",
    "--no-unwinding-assertions",
]

REASON_RULES = [
    ("timeout", re.compile(r"timeout|timed out|time limit|execution timeout", re.I)),
    ("oom", re.compile(r"out of memory|bad_alloc|cannot allocate|memory exhausted|std::bad_alloc", re.I)),
    (
        "solver_abort",
        re.compile(
            r"solver.*abort|smt.*fail|giving up|interrupted|reason unknown|"
            r"constraint.*failed|unable to solve",
            re.I,
        ),
    ),
    (
        "compile_or_parse_error",
        re.compile(
            r"parsing error|syntax error|cannot convert|compilation error|"
            r"error: expected|fatal error|no such file",
            re.I,
        ),
    ),
    ("resolved_vul", re.compile(r"VERIFICATION FAILED|Counterexample", re.I)),
    ("resolved_nvul", re.compile(r"VERIFICATION SUCCESSFUL", re.I)),
]


def ensure_esbmc_windows() -> Path:
    """Download and extract ESBMC Windows binary if missing."""
    exe = TOOLS_DIR / "bin" / "esbmc.exe"
    if exe.exists():
        return exe
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = TOOLS_DIR / "release-windows-latest.zip"
    if not zip_path.exists():
        print(f"[esbmc] downloading {ESBMC_WIN_URL}")
        urlretrieve(ESBMC_WIN_URL, zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(TOOLS_DIR)
    if not exe.exists():
        candidates = list(TOOLS_DIR.rglob("esbmc.exe"))
        if not candidates:
            raise FileNotFoundError(f"esbmc.exe not found under {TOOLS_DIR}")
        exe = candidates[0]
    return exe


def classify_esbmc_output(stdout: str, stderr: str, returncode: int) -> str:
    text = f"{stdout}\n{stderr}"
    for name, pattern in REASON_RULES:
        if pattern.search(text):
            return name
    if returncode != 0:
        return "nonzero_exit_other"
    return "other"


def run_esbmc_on_file(
    esbmc_exe: Path,
    c_file: Path,
    timeout_sec: int = 35,
) -> Dict[str, object]:
    cmd = [str(esbmc_exe), str(c_file), *ESBMC_ARGS]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            encoding="utf-8",
            errors="replace",
        )
        stdout, stderr, rc = proc.stdout, proc.stderr, proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        rc = -1
        timed_out = True
        stderr = stderr + "\n[wrapper] subprocess wall-clock timeout"

    reason = "timeout" if timed_out else classify_esbmc_output(stdout, stderr, rc)
    return {
        "returncode": rc,
        "reason": reason,
        "timed_out_wrapper": timed_out,
        "stdout_tail": stdout[-2000:],
        "stderr_tail": stderr[-2000:],
        "cmd": " ".join(cmd),
    }


def write_source_files(df, out_dir: Path) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping: Dict[str, Path] = {}
    for _, row in df.iterrows():
        fname = str(row["Filename"])
        path = out_dir / fname
        if not path.exists():
            path.write_text(str(row["Source code"]), encoding="utf-8")
        mapping[fname] = path
    return mapping
