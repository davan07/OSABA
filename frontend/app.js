(() => {
  "use strict";

  const MAX_JOBS = 20;

  const state = {
    mode: "baseline", // "baseline" | "aging" | "compare"
    presets: [],
    activePresetId: "report-baseline",
    jobs: [],
    limit: 20,
    agingInterval: 4,
    lastResponse: null,
    stepIndex: 0,
    playTimer: null,
    sources: null,
    activeSourceTab: "baseline",
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function priorityMeta(p) {
    if (p === 1) return { label: "High", cls: "prio-high", barCls: "p1" };
    if (p === 2) return { label: "Medium", cls: "prio-med", barCls: "p2" };
    return { label: "Low", cls: "prio-low", barCls: "p3" };
  }

  // Initialization
  async function init() {
    bindEvents();
    await Promise.all([checkHealth(), loadPresets()]);
    if (state.presets.length > 0) {
      applyPreset(state.presets[0].id, true);
    }
  }

  function bindEvents() {
    // Mode selector
    document.querySelectorAll(".segmented [data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode;
        document
          .querySelectorAll(".segmented [data-mode]")
          .forEach((b) => b.classList.toggle("active", b === btn));
        updateAgingFieldState();
        runSimulation();
      });
    });

    $("limitInput").addEventListener("change", () => {
      state.limit = Number($("limitInput").value);
    });

    $("agingInput").addEventListener("change", () => {
      state.agingInterval = Number($("agingInput").value);
    });

    $("addJobBtn").addEventListener("click", () => {
      if (state.jobs.length >= MAX_JOBS) {
        showValidation(`Maximum ${MAX_JOBS} print jobs allowed (MAX = 20).`);
        return;
      }
      const lastAt = state.jobs.length ? state.jobs[state.jobs.length - 1].at : 0;
      state.jobs.push({ at: lastAt + 1, bt: 4, priority: 1 });
      state.activePresetId = null;
      highlightActivePreset();
      renderJobTable();
    });

    $("resetPresetBtn").addEventListener("click", () => {
      const targetId = state.activePresetId || "report-baseline";
      applyPreset(targetId, true);
    });

    $("runSimBtn").addEventListener("click", () => runSimulation());

    // Playback controls
    $("stepStartBtn").addEventListener("click", () => setStepIndex(0));
    $("stepPrevBtn").addEventListener("click", () => setStepIndex(state.stepIndex - 1));
    $("stepNextBtn").addEventListener("click", () => setStepIndex(state.stepIndex + 1));
    $("stepEndBtn").addEventListener("click", () => {
      const steps = state.lastResponse?.primary?.steps || [];
      setStepIndex(Math.max(0, steps.length - 1));
    });
    $("stepPlayBtn").addEventListener("click", togglePlayback);
    $("stepSlider").addEventListener("input", (e) => {
      stopPlayback();
      setStepIndex(Number(e.target.value));
    });

    // Copy output
    $("copyOutputBtn").addEventListener("click", async () => {
      const text = $("rawOutputPre").textContent || "";
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        $("copyOutputBtn").textContent = "Copied!";
        setTimeout(() => {
          $("copyOutputBtn").textContent = "Copy Output";
        }, 1400);
      } catch {
        // Fallback ignored
      }
    });

    // Source modal
    $("openSourceBtn").addEventListener("click", openSourceModal);
    $("closeModalBtn").addEventListener("click", closeSourceModal);
    $("modalBackdrop").addEventListener("click", closeSourceModal);

    document.querySelectorAll(".modal-tabs [data-src]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeSourceTab = btn.dataset.src;
        document
          .querySelectorAll(".modal-tabs [data-src]")
          .forEach((b) => b.classList.toggle("active", b === btn));
        renderSourceCode();
      });
    });

    $("copySourceBtn").addEventListener("click", async () => {
      const code = $("sourceCodePre").textContent || "";
      if (!code) return;
      try {
        await navigator.clipboard.writeText(code);
        $("copySourceBtn").textContent = "Copied!";
        setTimeout(() => {
          $("copySourceBtn").textContent = "Copy C Code";
        }, 1400);
      } catch {
        // Fallback ignored
      }
    });
  }

  async function checkHealth() {
    const pill = $("engineStatus");
    const label = $("engineStatusText");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (res.ok && data.status === "ok") {
        pill.classList.add("ready");
        pill.classList.remove("error");
        label.textContent = "C Engine Ready (gcc)";
      } else {
        throw new Error(data.error || "Health check failed");
      }
    } catch (err) {
      pill.classList.add("error");
      pill.classList.remove("ready");
      label.textContent = "Backend Error";
      showValidation(err.message);
    }
  }

  async function loadPresets() {
    try {
      const res = await fetch("/api/presets");
      const data = await res.json();
      state.presets = data.presets || [];
      renderPresetButtons();
    } catch (err) {
      showValidation("Failed to load presets: " + err.message);
    }
  }

  function renderPresetButtons() {
    const wrap = $("presetPills");
    wrap.innerHTML = state.presets
      .map(
        (p) => `
        <button type="button" class="preset-btn ${
          p.id === state.activePresetId ? "active" : ""
        }" data-preset="${escapeHtml(p.id)}">
          <span>${escapeHtml(p.name)}</span>
          <span class="preset-tag">${escapeHtml(p.badge)}</span>
        </button>
      `
      )
      .join("");

    wrap.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.preset, true));
    });
  }

  function highlightActivePreset() {
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.preset === state.activePresetId);
    });
  }

  function applyPreset(presetId, autoRun) {
    const preset = state.presets.find((p) => p.id === presetId);
    if (!preset) return;
    state.activePresetId = preset.id;
    state.jobs = preset.jobs.map((j) => ({ at: j.at, bt: j.bt, priority: j.priority }));
    state.limit = preset.limit;
    state.agingInterval = preset.agingInterval || 4;

    $("limitInput").value = state.limit;
    $("agingInput").value = state.agingInterval;
    $("presetDescription").textContent = preset.description;

    highlightActivePreset();
    updateAgingFieldState();
    renderJobTable();
    if (autoRun) runSimulation();
  }

  function updateAgingFieldState() {
    const field = $("agingField");
    const input = $("agingInput");
    const enabled = state.mode === "aging" || state.mode === "compare";
    field.classList.toggle("disabled", !enabled);
    input.disabled = !enabled;
  }

  function renderJobTable() {
    const tbody = $("jobTableBody");
    tbody.innerHTML = state.jobs
      .map((job, idx) => {
        const meta = priorityMeta(Number(job.priority));
        return `
          <tr data-index="${idx}">
            <td><span class="job-id-pill">J${idx + 1}</span></td>
            <td><input type="number" class="job-at" min="0" max="10000" value="${job.at}" aria-label="J${idx + 1} Arrival Time" /></td>
            <td><input type="number" class="job-bt" min="1" max="1000" value="${job.bt}" aria-label="J${idx + 1} Printing Time" /></td>
            <td><input type="number" class="job-prio" min="1" max="1000" value="${job.priority}" aria-label="J${idx + 1} Priority" /></td>
            <td><span class="prio-pill ${meta.cls}">${meta.label}</span></td>
            <td>
              <button type="button" class="remove-row-btn" title="Remove job" ${
                state.jobs.length <= 1 ? "disabled" : ""
              }>✕</button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr").forEach((row) => {
      const idx = Number(row.dataset.index);
      row.querySelector(".job-at").addEventListener("input", (e) => {
        state.jobs[idx].at = Number(e.target.value);
        state.activePresetId = null;
        highlightActivePreset();
      });
      row.querySelector(".job-bt").addEventListener("input", (e) => {
        state.jobs[idx].bt = Number(e.target.value);
        state.activePresetId = null;
        highlightActivePreset();
      });
      row.querySelector(".job-prio").addEventListener("input", (e) => {
        const val = Number(e.target.value);
        state.jobs[idx].priority = val;
        const badge = row.querySelector(".prio-pill");
        const meta = priorityMeta(val);
        badge.className = `prio-pill ${meta.cls}`;
        badge.textContent = meta.label;
        state.activePresetId = null;
        highlightActivePreset();
      });
      row.querySelector(".remove-row-btn").addEventListener("click", () => {
        if (state.jobs.length <= 1) return;
        state.jobs.splice(idx, 1);
        state.activePresetId = null;
        highlightActivePreset();
        renderJobTable();
      });
    });

    clearValidation();
  }

  function showValidation(msg) {
    const box = $("validationAlert");
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  function clearValidation() {
    const box = $("validationAlert");
    box.textContent = "";
    box.classList.add("hidden");
  }

  function validateClientInputs() {
    const limit = Number($("limitInput").value);
    const agingInterval = Number($("agingInput").value);

    if (!Number.isInteger(limit) || limit <= 0) {
      return "Observation time limit must be a positive integer.";
    }
    if (
      (state.mode === "aging" || state.mode === "compare") &&
      (!Number.isInteger(agingInterval) || agingInterval <= 0)
    ) {
      return "Aging interval must be a positive integer.";
    }
    if (state.jobs.length < 1 || state.jobs.length > MAX_JOBS) {
      return `Number of jobs must be between 1 and ${MAX_JOBS}.`;
    }
    for (let i = 0; i < state.jobs.length; i++) {
      const j = state.jobs[i];
      if (
        !Number.isInteger(j.at) ||
        !Number.isInteger(j.bt) ||
        !Number.isInteger(j.priority) ||
        j.at < 0 ||
        j.bt <= 0 ||
        j.priority <= 0
      ) {
        return `Invalid job details for J${i + 1}: AT >= 0, BT > 0, Priority > 0.`;
      }
    }
    state.limit = limit;
    state.agingInterval = agingInterval;
    return null;
  }

  async function runSimulation() {
    stopPlayback();
    const err = validateClientInputs();
    if (err) {
      showValidation(err);
      return;
    }
    clearValidation();

    const btn = $("runSimBtn");
    btn.disabled = true;
    btn.textContent = "Running C Binary…";

    try {
      const res = await fetch("/api/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jobs: state.jobs,
          limit: state.limit,
          mode: state.mode,
          agingInterval: state.agingInterval,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Simulation failed.");
      }
      state.lastResponse = data;
      renderAllResults(data);
    } catch (e) {
      showValidation(e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Run C Simulation";
    }
  }

  function renderAllResults(data) {
    const primary = data.primary;
    const comparison = data.comparison;

    renderKPIs(primary);
    renderComparisonBanner(primary, comparison);
    renderGantt(primary, $("ganttContainer"), comparison ? "Baseline (printer_starvation.c — No Aging)" : null);

    if (comparison) {
      $("ganttCompareContainer").classList.remove("hidden");
      renderGantt(
        comparison,
        $("ganttCompareContainer"),
        `With Aging Remedy (printer_aging.c — Interval = ${comparison.agingInterval})`
      );
    } else {
      $("ganttCompareContainer").classList.add("hidden");
      $("ganttCompareContainer").innerHTML = "";
    }

    renderTables(primary);
    renderTerminal(primary);

    const steps = primary.steps || [];
    $("stepSlider").max = Math.max(0, steps.length - 1);
    setStepIndex(Math.max(0, steps.length - 1));
  }

  function renderKPIs(res) {
    const m = res.metrics;
    $("kpiCompleted").textContent = `${m.completedCount} / ${m.totalJobs}`;
    $("kpiCompletedSub").textContent = `Clock finished at t = ${res.finalTime}`;

    const waitEl = $("kpiWaiting");
    waitEl.textContent = `${m.waitingCount}`;
    waitEl.className = "kpi-value " + (m.starvedCount > 0 ? "warn" : "ok");
    $("kpiWaitingSub").textContent =
      m.starvedCount > 0
        ? `${m.starvedCount} starved (${m.starvedJobLabels.join(", ")})`
        : m.waitingCount > 0
        ? "Queued (no starvation)"
        : "All arrived jobs served";

    $("kpiAvgWT").textContent = m.completedCount > 0 ? m.avgWT.toFixed(2) : "—";
    $("kpiAvgTAT").textContent = m.completedCount > 0 ? m.avgTAT.toFixed(2) : "—";
    $("kpiUtil").textContent = `${m.utilizationPct.toFixed(1)}%`;
    $("kpiUtilSub").textContent = `${m.busyTime} busy / ${m.idleTime} idle units`;
  }

  function renderComparisonBanner(base, aging) {
    const box = $("comparisonSummary");
    if (!aging) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    box.classList.remove("hidden");

    const bM = base.metrics;
    const aM = aging.metrics;

    box.innerHTML = `
      <div class="panel-header" style="margin-bottom:4px;">
        <div>
          <h2>Baseline vs. Aging Remedy Comparison</h2>
          <p class="muted">
            Side-by-side execution of <code>printer_starvation.c</code> vs. <code>printer_aging.c</code>
            (Aging boost every ${aging.agingInterval} time units).
          </p>
        </div>
      </div>
      <div class="compare-grid">
        <div class="compare-metric">
          <div class="cm-label">Completed Jobs</div>
          <div class="cm-vals">
            <span>${bM.completedCount}</span>
            <span class="cm-arrow">→</span>
            <span class="${aM.completedCount >= bM.completedCount ? "cm-good" : ""}">${aM.completedCount}</span>
          </div>
        </div>
        <div class="compare-metric">
          <div class="cm-label">Starved Jobs</div>
          <div class="cm-vals">
            <span class="${bM.starvedCount > 0 ? "cm-bad" : ""}">${bM.starvedCount}</span>
            <span class="cm-arrow">→</span>
            <span class="${aM.starvedCount === 0 ? "cm-good" : "cm-bad"}">${aM.starvedCount}</span>
          </div>
        </div>
        <div class="compare-metric">
          <div class="cm-label">Avg Waiting Time (Completed)</div>
          <div class="cm-vals">
            <span>${bM.avgWT.toFixed(2)}</span>
            <span class="cm-arrow">→</span>
            <span>${aM.avgWT.toFixed(2)}</span>
          </div>
        </div>
        <div class="compare-metric">
          <div class="cm-label">Avg Turnaround (Completed)</div>
          <div class="cm-vals">
            <span>${bM.avgTAT.toFixed(2)}</span>
            <span class="cm-arrow">→</span>
            <span>${aM.avgTAT.toFixed(2)}</span>
          </div>
        </div>
      </div>
    `;
  }

  function renderGantt(res, container, subheading) {
    const horizon = Math.max(1, res.horizon || res.limit || 20);
    const limitPct = Math.min(100, (res.limit / horizon) * 100);

    const printerBlocks = res.ganttSegments
      .map((seg) => {
        const left = (seg.start / horizon) * 100;
        const width = ((seg.end - seg.start) / horizon) * 100;
        if (seg.type === "idle") {
          return `
            <div class="gantt-block idle"
                 style="left:${left}%;width:${width}%"
                 title="Printer IDLE from ${seg.start} to ${seg.end}">
              IDLE
            </div>
          `;
        }
        const meta = priorityMeta(seg.priority);
        const effText =
          res.mode === "aging" ? ` (Eff P${seg.effectivePriority})` : "";
        return `
          <div class="gantt-block ${meta.barCls}"
               data-job="${escapeHtml(seg.label)}"
               data-start="${seg.start}"
               data-end="${seg.end}"
               style="left:${left}%;width:${width}%"
               title="${escapeHtml(seg.label)}: ${seg.start} → ${seg.end} | AT=${seg.at}, BT=${seg.bt}, P=${seg.priority}${effText}">
            ${escapeHtml(seg.label)} (${seg.start}–${seg.end})
          </div>
        `;
      })
      .join("");

    const waitingLanes = res.waitingJobs
      .map((wj) => {
        const left = (wj.at / horizon) * 100;
        const end = Math.max(wj.at, res.finalTime);
        const width = Math.max(1.5, ((end - wj.at) / horizon) * 100);
        const cls = wj.starved ? "wait-starved" : "wait-queued";
        const reason = wj.starved
          ? `waits ${wj.waitingTime} (Starved behind ${wj.overtakenBy.join(", ")})`
          : `waits ${wj.waitingTime}`;
        return `
          <div class="gantt-lane">
            <div class="gantt-label">${escapeHtml(wj.label)}</div>
            <div class="gantt-track">
              <div class="gantt-limit-line" style="left:${limitPct}%" title="Observation Limit = ${res.limit}"></div>
              <div class="gantt-block ${cls}"
                   style="left:${left}%;width:${width}%"
                   title="${escapeHtml(wj.label)}: AT=${wj.at}, P=${wj.priority}, ${reason}">
                ${escapeHtml(wj.label)} (P${wj.priority}, AT=${wj.at}) ${reason}
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    // Axis ticks
    const tickStep = horizon <= 24 ? 2 : horizon <= 50 ? 5 : 10;
    const ticks = [];
    for (let t = 0; t <= horizon; t += tickStep) {
      ticks.push(t);
    }
    if (ticks[ticks.length - 1] !== horizon) ticks.push(horizon);

    const ticksHtml = ticks
      .map((t) => `<span class="gantt-tick" style="left:${(t / horizon) * 100}%">${t}</span>`)
      .join("");

    container.innerHTML = `
      ${subheading ? `<div class="gantt-subhead">${escapeHtml(subheading)}</div>` : ""}
      <div class="gantt-lane">
        <div class="gantt-label">Printer</div>
        <div class="gantt-track" id="${container.id}-printer-track">
          <div class="gantt-limit-line" style="left:${limitPct}%" title="Observation Limit = ${res.limit}"></div>
          <div class="gantt-clock-line hidden" id="${container.id}-clock-line"></div>
          ${printerBlocks}
        </div>
      </div>
      ${waitingLanes}
      <div class="gantt-axis">
        <div></div>
        <div class="gantt-ticks">${ticksHtml}</div>
      </div>
    `;
  }

  function renderTables(res) {
    const showEff = res.mode === "aging";
    $("completedHead").innerHTML = `
      <tr>
        <th>Job</th>
        <th>AT</th>
        <th>BT</th>
        <th>Priority</th>
        ${showEff ? "<th>Eff P</th>" : ""}
        <th>CT</th>
        <th>TAT</th>
        <th>WT</th>
      </tr>
    `;

    const cBody = $("completedBody");
    if (res.completedJobs.length === 0) {
      cBody.innerHTML = `<tr><td colspan="${showEff ? 8 : 7}" class="muted">No jobs completed within the observation limit.</td></tr>`;
    } else {
      const rows = res.completedJobs
        .map(
          (j) => `
          <tr>
            <td><strong>${escapeHtml(j.label)}</strong></td>
            <td>${j.at}</td>
            <td>${j.bt}</td>
            <td>${j.priority}</td>
            ${showEff ? `<td>${j.effectivePriority}</td>` : ""}
            <td>${j.ct}</td>
            <td>${j.tat}</td>
            <td>${j.wt}</td>
          </tr>
        `
        )
        .join("");
      const avgRow = `
        <tfoot>
          <tr>
            <td colspan="${showEff ? 6 : 5}">Averages (${res.metrics.completedCount} completed)</td>
            <td>${res.metrics.avgTAT.toFixed(2)}</td>
            <td>${res.metrics.avgWT.toFixed(2)}</td>
          </tr>
        </tfoot>
      `;
      cBody.innerHTML = rows + avgRow;
    }

    const wBody = $("waitingBody");
    if (res.waitingJobs.length === 0) {
      wBody.innerHTML = `<tr><td colspan="5" class="muted">No jobs are waiting at t = ${res.finalTime}.</td></tr>`;
    } else {
      wBody.innerHTML = res.waitingJobs
        .map((j) => {
          const prioTxt = showEff ? `${j.priority} (Eff ${j.effectivePriority})` : `${j.priority}`;
          const diag = j.starved
            ? `<span class="badge-starved">Starved</span> <span class="muted">by ${escapeHtml(j.overtakenBy.join(", "))}</span>`
            : `<span class="badge-queued">Queued</span> <span class="muted">behind equal priority</span>`;
          return `
            <tr>
              <td><strong>${escapeHtml(j.label)}</strong></td>
              <td>${prioTxt}</td>
              <td>${j.at}</td>
              <td><strong>${j.waitingTime}</strong></td>
              <td>${diag}</td>
            </tr>
          `;
        })
        .join("");
    }

    const naBox = $("notArrivedBox");
    if (res.notArrivedJobs.length > 0) {
      naBox.classList.remove("hidden");
      naBox.innerHTML =
        `<strong>Not yet arrived by t=${res.finalTime}:</strong> ` +
        res.notArrivedJobs
          .map((j) => `${escapeHtml(j.label)} (AT=${j.at}, P=${j.priority})`)
          .join(", ");
    } else {
      naBox.classList.add("hidden");
      naBox.innerHTML = "";
    }
  }

  function renderTerminal(res) {
    const progName = res.mode === "aging" ? "printer_aging" : "printer_starvation";
    $("termInTitle").textContent = `${progName} — input`;
    $("termOutTitle").textContent = `${progName} — output`;
    $("rawInputPre").textContent = res.rawInput;
    $("rawOutputPre").textContent = res.rawOutput;
  }

  // Step Playback
  function setStepIndex(nextIdx) {
    const primary = state.lastResponse?.primary;
    const steps = primary?.steps || [];
    if (steps.length === 0) return;

    const idx = Math.max(0, Math.min(steps.length - 1, nextIdx));
    state.stepIndex = idx;
    $("stepSlider").value = idx;

    const step = steps[idx];
    $("stepBadge").textContent = `Step ${idx + 1} / ${steps.length} • Clock t = ${step.time}`;
    $("stepTitle").textContent = step.title;
    $("stepDetail").textContent = step.detail;
    $("rqClock").textContent = `t = ${step.time}`;

    // Ready queue chips
    const rqList = $("readyQueueList");
    if (!step.readyQueue || step.readyQueue.length === 0) {
      rqList.innerHTML = `<span class="muted">Ready queue is empty.</span>`;
    } else {
      rqList.innerHTML = step.readyQueue
        .map((q) => {
          const isSelected = q.label === step.activeJob;
          const pTxt =
            primary.mode === "aging" && q.effectivePriority !== q.priority
              ? `P${q.priority}→Eff ${q.effectivePriority}`
              : `P${q.priority}`;
          return `
            <div class="rq-chip ${isSelected ? "selected" : ""}">
              <span>${escapeHtml(q.label)}</span>
              <span class="muted">${pTxt} • AT=${q.at} • wait=${q.waited}</span>
            </div>
          `;
        })
        .join("");
    }

    // Highlight active job & clock line on primary Gantt chart
    const horizon = Math.max(1, primary.horizon || primary.limit || 20);
    const clockLine = $("ganttContainer-clock-line");
    if (clockLine) {
      clockLine.classList.remove("hidden");
      clockLine.style.left = `${Math.min(100, (step.time / horizon) * 100)}%`;
    }

    $("ganttContainer")
      .querySelectorAll(".gantt-block[data-job]")
      .forEach((el) => {
        const start = Number(el.dataset.start);
        const label = el.dataset.job;
        const isCurrent = label === step.activeJob && start === step.time;
        const isFuture = step.event !== "observation_end" && start > step.time;
        el.classList.toggle("active-step", isCurrent);
        el.classList.toggle("dimmed", isFuture);
      });
  }

  function togglePlayback() {
    if (state.playTimer) {
      stopPlayback();
      return;
    }
    const steps = state.lastResponse?.primary?.steps || [];
    if (steps.length === 0) return;
    if (state.stepIndex >= steps.length - 1) {
      setStepIndex(0);
    }
    $("stepPlayBtn").textContent = "Pause";
    state.playTimer = setInterval(() => {
      const total = (state.lastResponse?.primary?.steps || []).length;
      if (state.stepIndex >= total - 1) {
        stopPlayback();
      } else {
        setStepIndex(state.stepIndex + 1);
      }
    }, 1100);
  }

  function stopPlayback() {
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    $("stepPlayBtn").textContent = "Play";
  }

  // Source Modal
  async function openSourceModal() {
    $("sourceModal").classList.remove("hidden");
    if (!state.sources) {
      try {
        const res = await fetch("/api/source");
        state.sources = await res.json();
      } catch (err) {
        $("sourceCodePre").textContent = "Failed to load source code: " + err.message;
        return;
      }
    }
    renderSourceCode();
  }

  function closeSourceModal() {
    $("sourceModal").classList.add("hidden");
  }

  function renderSourceCode() {
    if (!state.sources) return;
    const entry = state.sources[state.activeSourceTab];
    $("sourceCodePre").textContent = entry ? entry.code : "";
  }

  document.addEventListener("DOMContentLoaded", init);
})();
