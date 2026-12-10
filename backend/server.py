#!/usr/bin/env python3
"""
Backend server for "Starvation in a Priority-Based Printer Queue" prototype.

Compiles and executes the real C binaries (`printer_starvation.c` and
`printer_aging.c`), parses their verbatim outputs into structured JSON,
and serves both the REST API and the static frontend application.
"""

import argparse
import json
import mimetypes
import os
import re
import subprocess
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
C_DIR = ROOT_DIR / "c"
BIN_DIR = C_DIR / "bin"
FRONTEND_DIR = ROOT_DIR / "frontend"

BASELINE_SRC = C_DIR / "printer_starvation.c"
BASELINE_BIN = BIN_DIR / "printer_starvation"
AGING_SRC = C_DIR / "printer_aging.c"
AGING_BIN = BIN_DIR / "printer_aging"

MAX_JOBS = 20

PRESETS: List[Dict[str, Any]] = [
    {
        "id": "report-baseline",
        "name": "Report Baseline (Table 6.1)",
        "badge": "Starvation Demo",
        "description": (
            "Exact 7-job workload from Section 6.1 of the VVCE OS report "
            "(limit = 20). J1 arrives at t=0 with Priority 3 (Low), while J2–J7 "
            "arrive sequentially with Priority 1 (High), causing J1 to starve."
        ),
        "limit": 20,
        "agingInterval": 4,
        "jobs": [
            {"label": "J1", "at": 0, "bt": 3, "priority": 3},
            {"label": "J2", "at": 0, "bt": 4, "priority": 1},
            {"label": "J3", "at": 1, "bt": 4, "priority": 1},
            {"label": "J4", "at": 2, "bt": 4, "priority": 1},
            {"label": "J5", "at": 3, "bt": 4, "priority": 1},
            {"label": "J6", "at": 4, "bt": 4, "priority": 1},
            {"label": "J7", "at": 5, "bt": 4, "priority": 1},
        ],
    },
    {
        "id": "report-limit-30",
        "name": "Extended Window (Limit = 30)",
        "badge": "Section 6.6",
        "description": (
            "Same Table 6.1 workload with observation limit raised to 30. "
            "As noted in Section 6.6, J7 prints from 20 to 24 and J1 finally "
            "prints from 24 to 27 after waiting 24 time units."
        ),
        "limit": 30,
        "agingInterval": 4,
        "jobs": [
            {"label": "J1", "at": 0, "bt": 3, "priority": 3},
            {"label": "J2", "at": 0, "bt": 4, "priority": 1},
            {"label": "J3", "at": 1, "bt": 4, "priority": 1},
            {"label": "J4", "at": 2, "bt": 4, "priority": 1},
            {"label": "J5", "at": 3, "bt": 4, "priority": 1},
            {"label": "J6", "at": 4, "bt": 4, "priority": 1},
            {"label": "J7", "at": 5, "bt": 4, "priority": 1},
        ],
    },
    {
        "id": "idle-tiebreak",
        "name": "Idle Printer & Tie-Breaker",
        "badge": "Rule Demo",
        "description": (
            "Demonstrates idle clock forwarding (t=0 -> t=2), equal-priority "
            "tie-breaking by earlier arrival time, and non-preemptive execution."
        ),
        "limit": 20,
        "agingInterval": 3,
        "jobs": [
            {"label": "J1", "at": 2, "bt": 5, "priority": 2},
            {"label": "J2", "at": 2, "bt": 3, "priority": 3},
            {"label": "J3", "at": 4, "bt": 4, "priority": 1},
            {"label": "J4", "at": 5, "bt": 3, "priority": 2},
            {"label": "J5", "at": 14, "bt": 4, "priority": 1},
        ],
    },
    {
        "id": "starvation-storm",
        "name": "Heavy Starvation Storm",
        "badge": "10 Jobs",
        "description": (
            "Two low-priority jobs (Priority 4 and 5) arrive early and face a "
            "continuous wave of urgent Priority 1 & 2 print requests."
        ),
        "limit": 28,
        "agingInterval": 4,
        "jobs": [
            {"label": "J1", "at": 0, "bt": 4, "priority": 5},
            {"label": "J2", "at": 0, "bt": 3, "priority": 4},
            {"label": "J3", "at": 0, "bt": 4, "priority": 1},
            {"label": "J4", "at": 2, "bt": 5, "priority": 2},
            {"label": "J5", "at": 3, "bt": 4, "priority": 1},
            {"label": "J6", "at": 6, "bt": 4, "priority": 1},
            {"label": "J7", "at": 8, "bt": 3, "priority": 2},
            {"label": "J8", "at": 10, "bt": 5, "priority": 1},
            {"label": "J9", "at": 14, "bt": 4, "priority": 1},
            {"label": "J10", "at": 18, "bt": 4, "priority": 2},
        ],
    },
]


def ensure_compiled() -> Dict[str, str]:
    """Compile C programs if binaries are missing or stale."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    status = {}
    for name, src, binary in [
        ("baseline", BASELINE_SRC, BASELINE_BIN),
        ("aging", AGING_SRC, AGING_BIN),
    ]:
        needs_build = (
            not binary.exists()
            or src.stat().st_mtime > binary.stat().st_mtime
        )
        if needs_build:
            proc = subprocess.run(
                ["gcc", "-O2", "-Wall", "-Wextra", str(src), "-o", str(binary)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Failed to compile {src.name}: {proc.stderr.strip()}"
                )
            status[name] = "compiled"
        else:
            status[name] = "ready"
    return status


def validate_payload(data: Any) -> Tuple[List[Dict[str, int]], int, str, int]:
    """Validate incoming simulation JSON against the C program's rules."""
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")

    raw_jobs = data.get("jobs")
    if not isinstance(raw_jobs, list) or not (1 <= len(raw_jobs) <= MAX_JOBS):
        raise ValueError(f"Number of print jobs must be between 1 and {MAX_JOBS}.")

    try:
        limit = int(data.get("limit"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Observation time limit must be an integer.") from exc

    if limit <= 0 or limit > 10000:
        raise ValueError("Observation time limit must be between 1 and 10000.")

    mode = data.get("mode", "baseline")
    if mode not in ("baseline", "aging", "compare"):
        raise ValueError("Mode must be 'baseline', 'aging', or 'compare'.")

    aging_interval = data.get("agingInterval", 4)
    try:
        aging_interval = int(aging_interval)
    except (TypeError, ValueError) as exc:
        raise ValueError("Aging interval must be an integer.") from exc

    if aging_interval <= 0 or aging_interval > 1000:
        raise ValueError("Aging interval must be between 1 and 1000.")

    jobs: List[Dict[str, int]] = []
    for idx, item in enumerate(raw_jobs, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Job J{idx} must be an object.")
        try:
            at = int(item.get("at"))
            bt = int(item.get("bt"))
            priority = int(item.get("priority"))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Job J{idx} must have integer arrival, printing time, and priority."
            ) from exc

        if at < 0 or bt <= 0 or priority <= 0:
            raise ValueError(
                f"Invalid details for J{idx}: AT must be >= 0, BT > 0, Priority > 0."
            )
        if at > 10000 or bt > 1000 or priority > 1000:
            raise ValueError(f"Values for J{idx} exceed simulation bounds.")

        jobs.append({"id": idx, "at": at, "bt": bt, "priority": priority})

    return jobs, limit, mode, aging_interval


def build_raw_input_preview(
    jobs: List[Dict[str, int]],
    limit: int,
    with_aging: bool = False,
    aging_interval: int = 4,
) -> str:
    """Render an interactive stdin transcript matching Figure 6.1 of the report."""
    lines = [
        f"Enter number of print jobs: {len(jobs)}",
        f"Enter observation time limit: {limit}",
    ]
    if with_aging:
        lines.append(
            f"Enter aging interval (time units per priority boost): {aging_interval}"
        )
    for job in jobs:
        lines.append("")
        lines.append(f"Enter Arrival Time of J{job['id']}: {job['at']}")
        lines.append(f"Enter Printing Time of J{job['id']}: {job['bt']}")
        lines.append(f"Enter Priority of J{job['id']}: {job['priority']}")
    return "\n".join(lines)


def run_c_binary(
    jobs: List[Dict[str, int]],
    limit: int,
    with_aging: bool = False,
    aging_interval: int = 4,
) -> str:
    """Execute the compiled C binary via stdin/stdout."""
    stdin_tokens = [str(len(jobs)), str(limit)]
    if with_aging:
        stdin_tokens.append(str(aging_interval))
    for job in jobs:
        stdin_tokens.extend([str(job["at"]), str(job["bt"]), str(job["priority"])])
    stdin_data = "\n".join(stdin_tokens) + "\n"

    binary = AGING_BIN if with_aging else BASELINE_BIN
    proc = subprocess.run(
        [str(binary)],
        input=stdin_data,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"C binary exited with code {proc.returncode}: {proc.stderr.strip()}"
        )
    return proc.stdout


def parse_c_output(
    stdout: str,
    jobs: List[Dict[str, int]],
    limit: int,
    with_aging: bool = False,
    aging_interval: Optional[int] = None,
) -> Dict[str, Any]:
    """Parse verbatim C program stdout into structured timeline, tables, and metrics."""
    job_by_id = {job["id"]: job for job in jobs}

    # Extract clean output starting from --- PRINTING ORDER ---
    marker = "--- PRINTING ORDER"
    idx = stdout.find(marker)
    clean_console_output = stdout[idx:].strip() if idx != -1 else stdout.strip()

    timeline: List[Dict[str, Any]] = []
    completed_jobs: List[Dict[str, Any]] = []
    waiting_jobs: List[Dict[str, Any]] = []
    avg_wt = 0.0
    avg_tat = 0.0

    # Parse printing order lines
    if with_aging:
        order_re = re.compile(
            r"^J(\d+)\s*:\s*(\d+)\s+to\s+(\d+)\s+\[Base P=(\d+),\s*Eff P=(\d+)\]$"
        )
    else:
        order_re = re.compile(r"^J(\d+)\s*:\s*(\d+)\s+to\s+(\d+)$")

    completed_re = re.compile(
        r"^J(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(?:(\d+)\s+)?(\d+)\s+(\d+)\s+(\d+)$"
    )
    waiting_baseline_re = re.compile(
        r"^J(\d+)\s*:\s*Priority\s*=\s*(\d+),\s*Waiting Time\s*=\s*(\d+)$"
    )
    waiting_aging_re = re.compile(
        r"^J(\d+)\s*:\s*Priority\s*=\s*(\d+)\s*\(Eff\s*=\s*(\d+)\),\s*Waiting Time\s*=\s*(\d+)$"
    )

    section = None
    for raw_line in clean_console_output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("--- PRINTING ORDER"):
            section = "order"
            continue
        if line.startswith("--- COMPLETED JOBS"):
            section = "completed"
            continue
        if line.startswith("--- JOBS STILL WAITING"):
            section = "waiting"
            continue

        if section == "order":
            match = order_re.match(line)
            if match:
                job_id = int(match.group(1))
                start = int(match.group(2))
                end = int(match.group(3))
                src_job = job_by_id[job_id]
                eff_p = int(match.group(5)) if with_aging else src_job["priority"]
                timeline.append(
                    {
                        "type": "job",
                        "jobId": job_id,
                        "label": f"J{job_id}",
                        "start": start,
                        "end": end,
                        "at": src_job["at"],
                        "bt": src_job["bt"],
                        "priority": src_job["priority"],
                        "effectivePriority": eff_p,
                    }
                )
        elif section == "completed":
            if line.startswith("Average Waiting Time"):
                avg_wt = float(line.split("=")[-1].strip())
                continue
            if line.startswith("Average Turnaround Time"):
                avg_tat = float(line.split("=")[-1].strip())
                continue
            parts = line.split()
            if parts and parts[0].startswith("J") and parts[0][1:].isdigit():
                nums = [int(p) for p in parts[1:]]
                job_id = int(parts[0][1:])
                if with_aging and len(nums) == 7:
                    at, bt, prio, eff_p, ct, tat, wt = nums
                elif not with_aging and len(nums) == 6:
                    at, bt, prio, ct, tat, wt = nums
                    eff_p = prio
                else:
                    match = completed_re.match(line)
                    if not match:
                        continue
                    at = int(match.group(2))
                    bt = int(match.group(3))
                    prio = int(match.group(4))
                    eff_p = int(match.group(5)) if match.group(5) else prio
                    ct = int(match.group(6))
                    tat = int(match.group(7))
                    wt = int(match.group(8))
                completed_jobs.append(
                    {
                        "jobId": job_id,
                        "label": f"J{job_id}",
                        "at": at,
                        "bt": bt,
                        "priority": prio,
                        "effectivePriority": eff_p,
                        "ct": ct,
                        "tat": tat,
                        "wt": wt,
                    }
                )
        elif section == "waiting":
            if with_aging:
                m = waiting_aging_re.match(line)
                if m:
                    job_id = int(m.group(1))
                    prio = int(m.group(2))
                    eff_p = int(m.group(3))
                    wait_time = int(m.group(4))
                    src_job = job_by_id[job_id]
                    waiting_jobs.append(
                        {
                            "jobId": job_id,
                            "label": f"J{job_id}",
                            "at": src_job["at"],
                            "bt": src_job["bt"],
                            "priority": prio,
                            "effectivePriority": eff_p,
                            "waitingTime": wait_time,
                        }
                    )
            else:
                m = waiting_baseline_re.match(line)
                if m:
                    job_id = int(m.group(1))
                    prio = int(m.group(2))
                    wait_time = int(m.group(3))
                    src_job = job_by_id[job_id]
                    waiting_jobs.append(
                        {
                            "jobId": job_id,
                            "label": f"J{job_id}",
                            "at": src_job["at"],
                            "bt": src_job["bt"],
                            "priority": prio,
                            "effectivePriority": prio,
                            "waitingTime": wait_time,
                        }
                    )

    # Determine final clock value directly from timeline (matches C `time` variable)
    final_time = timeline[-1]["end"] if timeline else 0
    if not timeline:
        # If no job ran before limit, check if any unfinished job arrived < limit
        earliest = min((j["at"] for j in jobs), default=0)
        final_time = earliest if earliest < limit else 0

    # Build full gantt segments including idle intervals
    gantt_segments: List[Dict[str, Any]] = []
    cursor = 0
    busy_time = 0
    for seg in timeline:
        if seg["start"] > cursor:
            gantt_segments.append(
                {
                    "type": "idle",
                    "label": "IDLE",
                    "start": cursor,
                    "end": seg["start"],
                }
            )
        gantt_segments.append(seg)
        busy_time += seg["end"] - seg["start"]
        cursor = seg["end"]

    # Determine which waiting jobs were bypassed by lower-arrival or higher-priority jobs
    for wj in waiting_jobs:
        overtaken_by = [
            seg["label"]
            for seg in timeline
            if seg["start"] >= wj["at"] and seg["priority"] < wj["priority"]
        ]
        wj["overtakenBy"] = overtaken_by
        wj["starved"] = len(overtaken_by) > 0

    completed_ids = {j["jobId"] for j in completed_jobs}
    waiting_ids = {j["jobId"] for j in waiting_jobs}
    not_arrived_jobs = [
        {
            "jobId": j["id"],
            "label": f"J{j['id']}",
            "at": j["at"],
            "bt": j["bt"],
            "priority": j["priority"],
        }
        for j in jobs
        if j["id"] not in completed_ids and j["id"] not in waiting_ids
    ]

    horizon = max(limit, final_time)
    idle_time = max(0, final_time - busy_time)
    utilization_pct = round((busy_time / final_time) * 100, 1) if final_time > 0 else 0.0

    # Build step-by-step trace for interactive playback
    steps = build_step_trace(jobs, timeline, waiting_jobs, final_time, limit, with_aging, aging_interval)

    return {
        "mode": "aging" if with_aging else "baseline",
        "agingInterval": aging_interval,
        "limit": limit,
        "finalTime": final_time,
        "horizon": horizon,
        "timeline": timeline,
        "ganttSegments": gantt_segments,
        "completedJobs": completed_jobs,
        "waitingJobs": waiting_jobs,
        "notArrivedJobs": not_arrived_jobs,
        "metrics": {
            "completedCount": len(completed_jobs),
            "waitingCount": len(waiting_jobs),
            "notArrivedCount": len(not_arrived_jobs),
            "totalJobs": len(jobs),
            "avgWT": round(avg_wt, 2),
            "avgTAT": round(avg_tat, 2),
            "busyTime": busy_time,
            "idleTime": idle_time,
            "utilizationPct": utilization_pct,
            "starvedCount": sum(1 for w in waiting_jobs if w["starved"]),
            "starvedJobLabels": [w["label"] for w in waiting_jobs if w["starved"]],
        },
        "steps": steps,
        "rawInput": build_raw_input_preview(jobs, limit, with_aging, aging_interval or 4),
        "rawOutput": clean_console_output,
    }


def build_step_trace(
    jobs: List[Dict[str, int]],
    timeline: List[Dict[str, Any]],
    waiting_jobs: List[Dict[str, Any]],
    final_time: int,
    limit: int,
    with_aging: bool,
    aging_interval: Optional[int],
) -> List[Dict[str, Any]]:
    """Build deterministic step snapshots corresponding to each C loop iteration."""
    steps: List[Dict[str, Any]] = []
    done_ids = set()
    clock = 0

    def queue_at(t: int) -> List[Dict[str, Any]]:
        q = []
        for j in jobs:
            if j["id"] not in done_ids and j["at"] <= t:
                waited = t - j["at"]
                eff = j["priority"]
                if with_aging and aging_interval:
                    eff = max(1, j["priority"] - (waited // aging_interval))
                q.append(
                    {
                        "jobId": j["id"],
                        "label": f"J{j['id']}",
                        "at": j["at"],
                        "bt": j["bt"],
                        "priority": j["priority"],
                        "effectivePriority": eff,
                        "waited": waited,
                    }
                )
        return sorted(q, key=lambda x: (x["effectivePriority"], x["at"], x["jobId"]))

    for seg in timeline:
        if seg["start"] > clock:
            steps.append(
                {
                    "step": len(steps) + 1,
                    "time": seg["start"],
                    "event": "idle_jump",
                    "title": f"Printer idle from t={clock} to t={seg['start']}",
                    "detail": (
                        f"No jobs arrived by t={clock}; clock jumps directly to "
                        f"next arrival at t={seg['start']}."
                    ),
                    "activeJob": None,
                    "readyQueue": queue_at(seg["start"]),
                    "completedIds": sorted(done_ids),
                }
            )
            clock = seg["start"]

        ready_before = queue_at(seg["start"])
        reason = (
            f"Effective Priority {seg['effectivePriority']}"
            if with_aging
            else f"Priority {seg['priority']}"
        )
        steps.append(
            {
                "step": len(steps) + 1,
                "time": seg["start"],
                "endTime": seg["end"],
                "event": "dispatch",
                "title": f"Dispatch {seg['label']} ({seg['start']} → {seg['end']})",
                "detail": (
                    f"At t={seg['start']}, selected {seg['label']} ({reason}, "
                    f"AT={seg['at']}, BT={seg['bt']}). Non-preemptive run until t={seg['end']}."
                ),
                "activeJob": seg["label"],
                "readyQueue": ready_before,
                "completedIds": sorted(done_ids),
            }
        )
        done_ids.add(seg["jobId"])
        clock = seg["end"]

    steps.append(
        {
            "step": len(steps) + 1,
            "time": final_time,
            "event": "observation_end",
            "title": f"Observation window ended (t={final_time}, limit={limit})",
            "detail": (
                f"{len(done_ids)} job(s) completed, "
                f"{len(waiting_jobs)} job(s) still waiting in queue."
            ),
            "activeJob": None,
            "readyQueue": queue_at(final_time),
            "completedIds": sorted(done_ids),
        }
    )
    return steps


class PrinterQueueHandler(BaseHTTPRequestHandler):
    """HTTP handler for REST API and static frontend assets."""

    server_version = "PrinterQueuePrototype/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean and readable
        print(f"[HTTP] {self.address_string()} - {format % args}")

    def send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
            return
        mime, _ = mimetypes.guess_type(str(path))
        content = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        req_path = self.path.split("?", 1)[0]

        if req_path == "/api/health":
            try:
                build_status = ensure_compiled()
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "maxJobs": MAX_JOBS,
                        "binaries": build_status,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}
                )
            return

        if req_path == "/api/presets":
            self.send_json(HTTPStatus.OK, {"presets": PRESETS})
            return

        if req_path == "/api/source":
            self.send_json(
                HTTPStatus.OK,
                {
                    "baseline": {
                        "filename": "printer_starvation.c",
                        "code": BASELINE_SRC.read_text(encoding="utf-8"),
                    },
                    "aging": {
                        "filename": "printer_aging.c",
                        "code": AGING_SRC.read_text(encoding="utf-8"),
                    },
                },
            )
            return

        # Serve static frontend files
        if req_path in ("/", "/index.html"):
            self.send_file(FRONTEND_DIR / "index.html")
            return

        candidate = (FRONTEND_DIR / req_path.lstrip("/")).resolve()
        if FRONTEND_DIR.resolve() in candidate.parents and candidate.is_file():
            self.send_file(candidate)
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_POST(self) -> None:
        req_path = self.path.split("?", 1)[0]
        if req_path != "/api/simulate":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length."})
            return

        if content_length <= 0 or content_length > 1024 * 256:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid request payload size."})
            return

        try:
            body_bytes = self.rfile.read(content_length)
            payload = json.loads(body_bytes.decode("utf-8"))
            jobs, limit, mode, aging_interval = validate_payload(payload)
            ensure_compiled()

            if mode == "baseline":
                stdout = run_c_binary(jobs, limit, with_aging=False)
                result = parse_c_output(stdout, jobs, limit, with_aging=False)
                self.send_json(HTTPStatus.OK, {"primary": result, "comparison": None})
            elif mode == "aging":
                stdout = run_c_binary(
                    jobs, limit, with_aging=True, aging_interval=aging_interval
                )
                result = parse_c_output(
                    stdout,
                    jobs,
                    limit,
                    with_aging=True,
                    aging_interval=aging_interval,
                )
                self.send_json(HTTPStatus.OK, {"primary": result, "comparison": None})
            else:
                baseline_out = run_c_binary(jobs, limit, with_aging=False)
                aging_out = run_c_binary(
                    jobs, limit, with_aging=True, aging_interval=aging_interval
                )
                baseline_res = parse_c_output(baseline_out, jobs, limit, with_aging=False)
                aging_res = parse_c_output(
                    aging_out,
                    jobs,
                    limit,
                    with_aging=True,
                    aging_interval=aging_interval,
                )
                self.send_json(
                    HTTPStatus.OK,
                    {"primary": baseline_res, "comparison": aging_res},
                )
        except ValueError as exc:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Priority-Based Printer Queue Prototype server."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    args = parser.parse_args()

    build_status = ensure_compiled()
    print(f"C binaries status: {build_status}")
    server = ReusableThreadingHTTPServer((args.host, args.port), PrinterQueueHandler)
    print(f"Printer Queue Prototype running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()


if __name__ == "__main__":
    main()
