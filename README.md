# Starvation in a Priority-Based Printer Queue — Full-Stack Prototype

Interactive web prototype for the Operating Systems (`1BCIOS303`) Activity Based Assessment report (*VVCE, Dept. of CSE (AI&ML)*), backed directly by the compiled C simulation programs.

## Project Structure

- `c/printer_starvation.c` — Exact non-preemptive priority scheduling C implementation from the report (baseline starvation demo).
- `c/printer_aging.c` — Aging remedy extension (Section 3.5 & 7) that boosts waiting jobs' effective priority over time.
- `backend/server.py` — Zero-dependency Python HTTP + REST API server that compiles and executes the real C binaries, parses stdout into structured JSON, and serves the frontend.
- `frontend/` — Interactive dashboard (`index.html`, `styles.css`, `app.js`) with job queue editor, report presets, Gantt & starvation timeline, step-by-step ready-queue walkthrough, comparison mode, and live C terminal I/O.

## Running the Prototype

```bash
python3 backend/server.py --port 8000
```

Or via `make`:

```bash
make run
```

Then open <http://127.0.0.1:8000> in your browser.
