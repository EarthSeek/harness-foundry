(() => {
  "use strict";

  const ALL_SCOPES = [
    "global-win",
    "global-wsl2",
    "deepseek-harness",
    "workbuddy",
    "codex",
    "antigravity",
    "zcode",
    "claude-code",
  ];
  const PRIO_ORDER = { P0: 0, L1: 1, L2: 2, L3: 3, P3: 4 };

  function detectInitialLang() {
    const saved = localStorage.getItem("wao_lang");
    if (saved && window.__WAO_I18N__[saved]) return saved;
    const nav = (navigator.language || "zh-CN").toLowerCase();
    return nav.startsWith("zh") ? "zh-CN" : "en";
  }

  const state = {
    data: null,
    lang: detectInitialLang(),
    selectedScopes: new Set(ALL_SCOPES),
    playbookPrio: "all",
    selectedTier0Idx: 0,
    fsScale: "log",
    speedupCat: "all",
    selectedTier1Idx: 0,
    charts: {},
  };

  const T = () => window.__WAO_I18N__[state.lang] || window.__WAO_I18N__["zh-CN"];

  function getThemeColors() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    return {
      text: isLight ? "#0f172a" : "#e8eefc",
      muted: isLight ? "#52627e" : "#93a4c8",
      grid: isLight ? "#e2e8f0" : "#253358",
      emerald: "#10b981",
      sky: "#38bdf8",
      indigo: "#6366f1",
      amber: "#f59e0b",
      rose: "#f43f5e",
      purple: "#a855f7",
    };
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtNum(n, digits = 2) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    const num = Number(n);
    if (Number.isInteger(num)) return num.toLocaleString("en-US");
    return num.toLocaleString("en-US", { maximumFractionDigits: digits });
  }

  function initChart(domId) {
    const el = document.getElementById(domId);
    if (!el) return null;
    if (typeof window.echarts === "undefined") {
      el.innerHTML = '<div class="chart-fallback">ECharts CDN unavailable offline — structured data tables remain 100% available.</div>';
      return null;
    }
    if (!state.charts[domId]) {
      state.charts[domId] = window.echarts.init(el);
    }
    return state.charts[domId];
  }

  function applyStaticI18n() {
    const t = T();
    document.documentElement.lang = state.lang;
    document.title = t.pageTitle;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (typeof t[k] === "string") el.textContent = t[k];
    });
    const searchEl = document.getElementById("compat-search");
    if (searchEl) searchEl.placeholder = t.compatSearchPlaceholder;
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    document.getElementById("theme-toggle").textContent = isLight ? t.themeDark : t.themeLight;
    document.getElementById("lang-select").value = state.lang;
  }

  function renderKPIs() {
    const t = T();
    const { summary, tier1_runs, observational_telemetry } = state.data;
    const t1 = tier1_runs[0];
    const flaskArm = t1 ? t1.arms[0] : null;
    const cacheRatio = flaskArm
      ? ((flaskArm.tokens.cache_read / Math.max(1, flaskArm.tokens.fresh_input + flaskArm.tokens.cache_read)) * 100).toFixed(1)
      : "—";
    const hs = observational_telemetry?.harnesses || [];
    const minCache = hs.length ? Math.min(...hs.map((h) => h.cache_read_pct)) : 0;
    const maxCache = hs.length ? Math.max(...hs.map((h) => h.cache_read_pct)) : 0;

    const cards = [
      { label: t.kpiFsLabel, value: `${summary.max_fs_speedup_x}×`, sub: t.kpiFsSub, cls: "kpi-accent-emerald" },
      { label: t.kpiPathLabel, value: `${summary.max_path_speedup_x}×`, sub: t.kpiPathSub, cls: "kpi-accent-sky" },
      {
        label: t.kpiCacheLabel,
        value: `${minCache}%–${maxCache}%`,
        sub: t.kpiCacheSubFmt(fmtNum(summary.observational_requests, 0)),
        cls: "kpi-accent-emerald",
      },
      { label: t.kpiCodexLabel, value: "5 / 5", sub: t.kpiCodexSub, cls: "kpi-accent-emerald" },
      {
        label: t.kpiFlaskLabel,
        value: t1?.quality_gate?.tests_passed ? `${t1.quality_gate.tests_passed} passed` : "Pass",
        sub: t1?.quality_gate?.test_duration_s ? t.kpiFlaskSubFmt(t1.quality_gate.test_duration_s, cacheRatio) : "",
        cls: "kpi-accent-amber",
      },
      {
        label: t.kpiScopeLabel,
        value: `${summary.harnesses_tracked} / ${summary.playbook_items} / ${summary.skills_published}`,
        sub: t.kpiScopeSubFmt(summary.tier0_run_count, summary.tier1_run_count),
        cls: "kpi-accent-sky",
      },
    ];

    document.getElementById("kpi-grid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card ${c.cls}">
        <div class="kpi-label">${esc(c.label)}</div>
        <div class="kpi-value">${esc(c.value)}</div>
        <div class="kpi-sub">${esc(c.sub)}</div>
      </div>`
      )
      .join("");

    document.getElementById("data-freshness").textContent = t.freshnessFmt(
      state.data.latest_data_date,
      summary.tier0_run_count + summary.tier1_run_count,
      fmtNum(summary.observational_requests, 0)
    );
  }

  function buildAgentPrompt(filteredItems) {
    const t = T();
    const selectedNames = [...state.selectedScopes].map((s) => t.scopeLabels[s] || s);
    const isZh = state.lang === "zh-CN";
    const lines = filteredItems.map((it) => {
      const title = isZh ? it.title_zh : it.title_en;
      return `- [${it.priority}][${t.scopeLabels[it.scope] || it.scope}] ${title} | check: \`${it.check_cmd}\``;
    });

    if (isZh) {
      return [
        `请按以下优先级清单对我本机的 AI Agent 执行环境做一次【严格只读、零写入、零凭据泄露】自查，覆盖范围：${selectedNames.join("、")}。`,
        "",
        "【硬性红线】",
        "1. 本轮严禁修改任何持久配置、安装/卸载软件或启动未授权的 Agent 进程；路径脱敏为 %USERPROFILE% / <user>，严禁打印密钥/Token/真实用户名/git config --global --list。",
        "2. 严禁以降低模型等级、降低思考强度、关闭沙箱/防病毒或安装 RTK/Headroom 等有损压缩代理作为建议。",
        "",
        "【按优先级逐项只读核查】",
        ...lines,
        "",
        "【请输出 5 个清晰区块并等我批准后再执行任何改动】",
        "1. 已健康项（跳过）  2. P0 安全止血/报错修复  3. L1 必做高收益（附原值与精确回退）  4. L2/L3 按需进阶  5. P3 反模式风险提醒。",
      ].join("\n");
    }
    return [
      `Run a STRICTLY READ-ONLY, ZERO-WRITE, ZERO-CREDENTIAL-LEAK audit of my Windows/WSL2 AI coding agent environment covering: ${selectedNames.join(", ")}.`,
      "",
      "[Hard Safety Redlines]",
      "1. Do NOT modify persistent settings, install/uninstall software, or launch idle/restricted agent CLIs. Redact paths to %USERPROFILE% / <user>; never print keys, tokens, or `git config --global --list`.",
      "2. Never recommend downgrading model tier, lowering reasoning effort, disabling OS sandboxes/AV, or installing lossy output proxies (RTK/Headroom).",
      "",
      "[Prioritized Read-Only Checks]",
      ...lines,
      "",
      "[Output 5 concise sections and wait for my approval before making any changes]",
      "1. Already Healthy (Skip)  2. P0 Security/Blocker Fixes  3. L1 Must-Dos (with current values & rollback)  4. L2/L3 Optional & Dual-Track  5. P3 Anti-Pattern Warnings.",
    ].join("\n");
  }

  function renderPlaybooks() {
    const t = T();
    const isZh = state.lang === "zh-CN";
    const items = (state.data.playbooks?.items || []).slice();

    // Render scope filter chips
    document.getElementById("scope-chips").innerHTML = ALL_SCOPES.map((sc) => {
      const active = state.selectedScopes.has(sc) ? "active" : "";
      return `<button type="button" class="chip-toggle ${active}" data-scope="${sc}">${active ? "✓ " : "+ "}${esc(t.scopeLabels[sc] || sc)}</button>`;
    }).join("");

    document.querySelectorAll(".chip-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sc = btn.dataset.scope;
        if (state.selectedScopes.has(sc)) {
          if (state.selectedScopes.size > 1) state.selectedScopes.delete(sc);
        } else {
          state.selectedScopes.add(sc);
        }
        renderPlaybooks();
      });
    });

    const filtered = items
      .filter((it) => state.selectedScopes.has(it.scope))
      .filter((it) => state.playbookPrio === "all" || it.priority === state.playbookPrio)
      .sort((a, b) => (PRIO_ORDER[a.priority] ?? 9) - (PRIO_ORDER[b.priority] ?? 9));

    document.getElementById("agent-prompt-preview").value = buildAgentPrompt(filtered);

    const prioBadge = (p) => {
      if (p === "P0") return '<span class="badge badge-fail">P0</span>';
      if (p === "L1") return '<span class="badge badge-pass">L1</span>';
      if (p === "L2") return '<span class="badge badge-info">L2</span>';
      if (p === "L3") return '<span class="badge badge-info">L3</span>';
      return '<span class="badge badge-warn">P3</span>';
    };

    document.getElementById("playbook-table-wrap").innerHTML = `
      <table>
        <thead>
          <tr>
            <th>${esc(t.colPriority)}</th>
            <th>${esc(t.colScope)}</th>
            <th>${esc(t.colAction)}</th>
            <th>${esc(t.colCheck)}</th>
            <th>${esc(t.colFixRollback)}</th>
          </tr>
        </thead>
        <tbody>
          ${filtered
            .map(
              (it) => `<tr>
                <td>${prioBadge(it.priority)}<div class="muted small" style="margin-top:4px"><code>${esc(it.id)}</code></div></td>
                <td><span class="badge badge-info">${esc(t.scopeLabels[it.scope] || it.scope)}</span></td>
                <td>
                  <strong>${esc(isZh ? it.title_zh : it.title_en)}</strong>
                  <div class="muted small" style="margin-top:4px">${esc(isZh ? it.why_zh : it.why_en)}</div>
                </td>
                <td><code class="cmd-inline">${esc(it.check_cmd)}</code></td>
                <td class="small">
                  <div><strong>${isZh ? "做法" : "Fix"}:</strong> ${esc(isZh ? it.fix_zh : it.fix_en)}</div>
                  <div class="muted" style="margin-top:4px"><strong>${isZh ? "回退" : "Rollback"}:</strong> ${esc(isZh ? it.rollback_zh : it.rollback_en)}</div>
                </td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  function renderSixHarnessTelemetry() {
    const t = T();
    const obs = state.data.observational_telemetry;
    if (!obs || !obs.harnesses || !obs.harnesses.length) return;
    const isZh = state.lang === "zh-CN";
    document.getElementById("six-harness-note").textContent = isZh ? obs.methodology_note_zh : obs.methodology_note_en;

    const hs = obs.harnesses.slice().sort((a, b) => b.cache_read_pct - a.cache_read_pct);
    const c = getThemeColors();

    const cacheChart = initChart("chart-six-cache");
    if (cacheChart) {
      cacheChart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (ps) => {
              const h = hs[ps[0].dataIndex];
              return `<strong>${esc(h.harness_name)}</strong><br/>${t.sixCacheHit}: <strong>${h.cache_read_pct}%</strong><br/>${t.sixReqs}: ${fmtNum(h.request_count, 0)} (${h.session_count} ${t.sixSessions})`;
            },
          },
          grid: { left: 150, right: 56, top: 14, bottom: 26 },
          xAxis: {
            type: "value",
            min: 80,
            max: 100,
            axisLabel: { color: c.muted, formatter: (v) => `${v}%` },
            splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
          },
          yAxis: {
            type: "category",
            data: hs.map((h) => h.harness_name),
            axisLabel: { color: c.text, fontSize: 11 },
            axisLine: { lineStyle: { color: c.grid } },
          },
          series: [
            {
              type: "bar",
              barMaxWidth: 22,
              itemStyle: { color: c.emerald, borderRadius: [0, 6, 6, 0] },
              label: { show: true, position: "right", color: c.text, formatter: (p) => `${p.value}%` },
              data: hs.map((h) => h.cache_read_pct),
            },
          ],
        },
        true
      );
    }

    const latHs = obs.harnesses.filter((h) => h.latency_ms_median != null).sort((a, b) => a.latency_ms_median - b.latency_ms_median);
    const latChart = initChart("chart-six-latency");
    if (latChart) {
      latChart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => `${fmtNum(v, 0)} ms` },
          legend: { top: 0, textStyle: { color: c.text } },
          grid: { left: 66, right: 18, top: 34, bottom: 38 },
          xAxis: {
            type: "category",
            data: latHs.map((h) => h.app_type.toUpperCase()),
            axisLabel: { color: c.text, fontSize: 11 },
            axisLine: { lineStyle: { color: c.grid } },
          },
          yAxis: {
            type: "value",
            name: "ms",
            nameTextStyle: { color: c.muted },
            axisLabel: { color: c.muted },
            splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
          },
          series: [
            {
              name: t.sixTtftMed,
              type: "bar",
              barMaxWidth: 28,
              itemStyle: { color: c.sky, borderRadius: [5, 5, 0, 0] },
              data: latHs.map((h) => h.ttft_ms_median ?? 0),
            },
            {
              name: t.sixLatMed,
              type: "bar",
              barMaxWidth: 28,
              itemStyle: { color: c.indigo, borderRadius: [5, 5, 0, 0] },
              data: latHs.map((h) => h.latency_ms_median ?? 0),
            },
          ],
        },
        true
      );
    }

    document.getElementById("six-harness-table").innerHTML = `
      <table>
        <thead>
          <tr>
            <th>Harness</th>
            <th class="num">${esc(t.sixReqs)}</th>
            <th class="num">${esc(t.sixSessions)}</th>
            <th class="num">${esc(t.sixCacheHit)}</th>
            <th class="num">${esc(t.sixFreshPct)}</th>
            <th class="num">${esc(t.sixLatMed)}</th>
            <th class="num">${esc(t.sixTtftMed)}</th>
            <th>${esc(t.sixSemantics)}</th>
          </tr>
        </thead>
        <tbody>
          ${obs.harnesses
            .map(
              (h) => `<tr>
                <td><strong>${esc(h.harness_name)}</strong></td>
                <td class="num">${fmtNum(h.request_count, 0)}</td>
                <td class="num">${fmtNum(h.session_count, 0)}</td>
                <td class="num"><span class="badge badge-pass">${h.cache_read_pct}%</span></td>
                <td class="num">${h.fresh_input_pct}%</td>
                <td class="num">${h.latency_ms_median != null ? fmtNum(h.latency_ms_median, 0) + " ms" : esc(t.sixNoLatNote)}</td>
                <td class="num">${h.ttft_ms_median != null ? fmtNum(h.ttft_ms_median, 0) + " ms" : esc(t.sixNoLatNote)}</td>
                <td class="small muted"><code>${esc(h.semantics)}</code></td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  function renderFsChart() {
    const t = T();
    const run = state.data.tier0_runs[state.selectedTier0Idx];
    if (!run) return;
    document.getElementById("fs-corpus-desc").textContent =
      `${run.title} · Corpus: ${fmtNum(run.corpus.file_count, 0)} files (${run.corpus.kind}) · OS: ${run.machine_profile.os_name} ${run.machine_profile.os_build}`;

    const fsMetrics = run.metrics.filter((m) => m.suite === "fs_search");
    const envs = [...new Set(fsMetrics.map((m) => m.env))];
    const fdVals = envs.map((e) => fsMetrics.find((m) => m.env === e && m.metric_id.startsWith("fd_"))?.median ?? null);
    const rgVals = envs.map((e) => fsMetrics.find((m) => m.env === e && m.metric_id.startsWith("rg_"))?.median ?? null);

    const c = getThemeColors();
    const chart = initChart("chart-fs");
    if (chart) {
      chart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => (v == null ? "N/A" : `${v} ms`) },
          legend: { top: 0, textStyle: { color: c.text } },
          grid: { left: 68, right: 24, top: 42, bottom: 40 },
          xAxis: { type: "category", data: envs, axisLabel: { color: c.text }, axisLine: { lineStyle: { color: c.grid } } },
          yAxis: {
            type: state.fsScale,
            name: t.fsYAxis,
            nameTextStyle: { color: c.muted },
            axisLabel: { color: c.muted },
            splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
          },
          series: [
            { name: t.fsLegendFd, type: "bar", barMaxWidth: 46, itemStyle: { color: c.sky, borderRadius: [6, 6, 0, 0] }, label: { show: true, position: "top", color: c.text, formatter: (p) => `${p.value} ms` }, data: fdVals },
            { name: t.fsLegendRg, type: "bar", barMaxWidth: 46, itemStyle: { color: c.emerald, borderRadius: [6, 6, 0, 0] }, label: { show: true, position: "top", color: c.text, formatter: (p) => `${p.value} ms` }, data: rgVals },
          ],
        },
        true
      );
    }

    document.getElementById("fs-table-wrap").innerHTML = `
      <table>
        <thead>
          <tr><th>Metric</th><th>Environment</th><th class="num">Median</th><th class="num">Min</th><th class="num">P95</th><th class="num">Runs</th><th>Notes</th></tr>
        </thead>
        <tbody>
          ${fsMetrics
            .map(
              (m) => `<tr>
                <td><code>${esc(m.metric_id)}</code></td>
                <td>${esc(m.env)}</td>
                <td class="num"><strong>${fmtNum(m.median)} ${esc(m.unit)}</strong></td>
                <td class="num">${fmtNum(m.min)}</td>
                <td class="num">${fmtNum(m.p95)}</td>
                <td class="num">${esc(m.runs)}</td>
                <td class="muted">${esc(m.notes || "")}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  function renderSpeedupsChart() {
    const allCmps = [];
    for (const run of state.data.tier0_runs) {
      for (const cmp of run.comparisons || []) {
        allCmps.push({ ...cmp, runKind: run.dataset_kind });
      }
    }
    const filtered = allCmps
      .filter((x) => state.speedupCat === "all" || x.category === state.speedupCat)
      .sort((a, b) => a.speedup_ratio - b.speedup_ratio);

    const c = getThemeColors();
    const chart = initChart("chart-speedups");
    if (!chart) return;
    chart.setOption(
      {
        backgroundColor: "transparent",
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (params) => {
            const item = filtered[params[0].dataIndex];
            return `<strong>${esc(item.title)}</strong><br/>${esc(item.baseline_label)}: ${fmtNum(item.baseline_val)} ${esc(item.unit)}<br/>${esc(item.optimized_label)}: ${fmtNum(item.optimized_val)} ${esc(item.unit)}<br/><strong>${fmtNum(item.speedup_ratio)}×</strong>`;
          },
        },
        grid: { left: 195, right: 64, top: 18, bottom: 32 },
        xAxis: {
          type: "log",
          axisLabel: { color: c.muted, formatter: (v) => `${v}×` },
          splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
        },
        yAxis: {
          type: "category",
          data: filtered.map((x) => x.title.replace(/\s*\([^)]*\)/g, "").slice(0, 34)),
          axisLabel: { color: c.text, fontSize: 11 },
          axisLine: { lineStyle: { color: c.grid } },
        },
        series: [
          {
            type: "bar",
            barMaxWidth: 22,
            data: filtered.map((x) => ({
              value: x.speedup_ratio,
              itemStyle: { color: x.runKind === "synthetic-standard" ? c.sky : c.emerald, borderRadius: [0, 6, 6, 0] },
            })),
            label: { show: true, position: "right", color: c.text, formatter: (p) => `${p.value}×` },
          },
        ],
      },
      true
    );
  }

  function renderShellChart() {
    const run = state.data.tier0_runs[state.selectedTier0Idx];
    if (!run) return;
    const rows = run.metrics
      .filter((m) => ["shell_spawn", "sandbox", "path_hygiene", "ssh_tunnel"].includes(m.suite) && m.unit === "ms")
      .sort((a, b) => a.median - b.median);

    const c = getThemeColors();
    const chart = initChart("chart-shell");
    if (!chart) return;
    chart.setOption(
      {
        backgroundColor: "transparent",
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (params) => {
            const m = rows[params[0].dataIndex];
            return `<strong>${esc(m.label)}</strong><br/>${esc(m.env)}: <strong>${fmtNum(m.median)} ms</strong> (${m.runs} runs)<br/>${esc(m.notes || "")}`;
          },
        },
        grid: { left: 195, right: 70, top: 18, bottom: 32 },
        xAxis: { type: "log", axisLabel: { color: c.muted }, splitLine: { lineStyle: { color: c.grid, type: "dashed" } } },
        yAxis: {
          type: "category",
          data: rows.map((m) => m.label.slice(0, 34)),
          axisLabel: { color: c.text, fontSize: 11 },
          axisLine: { lineStyle: { color: c.grid } },
        },
        series: [
          {
            type: "bar",
            barMaxWidth: 20,
            data: rows.map((m) => ({
              value: Math.max(0.1, m.median),
              itemStyle: { color: m.status === "fail" ? c.rose : m.status === "observed" ? c.amber : c.indigo, borderRadius: [0, 6, 6, 0] },
            })),
            label: { show: true, position: "right", color: c.text, formatter: (p) => `${p.value} ms` },
          },
        ],
      },
      true
    );
  }

  function renderTier1() {
    const run = state.data.tier1_runs[state.selectedTier1Idx];
    if (!run) return;
    const qg = run.quality_gate;
    const modeBadge = run.design_mode === "single-acceptance" ? "badge-warn" : "badge-info";
    const qgBadge = qg.passed ? "badge-pass" : "badge-fail";

    document.getElementById("tier1-meta-strip").innerHTML = `
      <span class="badge ${modeBadge}">${esc(run.design_mode)}</span>
      <span class="badge ${qgBadge}">Quality Gate: ${qg.passed ? "PASS" : "VETO"}${qg.tests_passed != null ? ` (${qg.tests_passed}/${qg.tests_total} in ${qg.test_duration_s}s)` : ""}</span>
      <span class="badge badge-info">Billing: ${esc(run.billing_mode)}</span>
      <span class="muted"><strong>${esc(run.repo_under_test)}</strong> — ${esc(run.task_summary)}</span>
    `;

    const c = getThemeColors();
    const arms = run.arms;
    const armLabels = arms.map((a) => a.label);

    const tokChart = initChart("chart-tier1-tokens");
    if (tokChart) {
      tokChart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: { top: 0, textStyle: { color: c.text } },
          grid: { left: 72, right: 20, top: 38, bottom: 36 },
          xAxis: { type: "category", data: armLabels, axisLabel: { color: c.text, fontSize: 11 } },
          yAxis: {
            type: "value",
            axisLabel: { color: c.muted, formatter: (v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : v) },
            splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
          },
          series: [
            { name: "fresh_input", type: "bar", stack: "tok", barMaxWidth: 58, itemStyle: { color: c.sky }, data: arms.map((a) => a.tokens.fresh_input) },
            { name: "cache_read", type: "bar", stack: "tok", barMaxWidth: 58, itemStyle: { color: c.emerald }, data: arms.map((a) => a.tokens.cache_read) },
            { name: "cache_write", type: "bar", stack: "tok", barMaxWidth: 58, itemStyle: { color: c.amber }, data: arms.map((a) => a.tokens.cache_write) },
            { name: "output", type: "bar", stack: "tok", barMaxWidth: 58, itemStyle: { color: c.purple }, data: arms.map((a) => a.tokens.output) },
          ],
        },
        true
      );
    }

    const latChart = initChart("chart-tier1-latency");
    if (latChart) {
      latChart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => `${fmtNum(v, 0)} ms` },
          legend: { top: 0, textStyle: { color: c.text } },
          grid: { left: 72, right: 20, top: 38, bottom: 36 },
          xAxis: { type: "category", data: armLabels, axisLabel: { color: c.text, fontSize: 11 } },
          yAxis: { type: "value", axisLabel: { color: c.muted }, splitLine: { lineStyle: { color: c.grid, type: "dashed" } } },
          series: [
            { name: "TTFT Median", type: "bar", barMaxWidth: 34, itemStyle: { color: c.sky }, data: arms.map((a) => a.ttft_ms_median ?? 0) },
            { name: "Min Latency", type: "bar", barMaxWidth: 34, itemStyle: { color: c.emerald }, data: arms.map((a) => a.latency_ms_min ?? 0) },
            { name: "Median Latency", type: "bar", barMaxWidth: 34, itemStyle: { color: c.indigo }, data: arms.map((a) => a.latency_ms_median ?? 0) },
            { name: "Max Latency", type: "bar", barMaxWidth: 34, itemStyle: { color: c.amber }, data: arms.map((a) => a.latency_ms_max ?? 0) },
          ],
        },
        true
      );
    }

    document.getElementById("tier1-arms-table").innerHTML = `
      <table>
        <thead>
          <tr>
            <th>Arm</th><th>Harness &amp; Model</th><th>Sandbox</th>
            <th class="num">Steps</th><th class="num">Fresh In</th><th class="num">Cache Read</th>
            <th class="num">Output</th><th class="num">Cache Hit</th><th class="num">Est. USD</th>
          </tr>
        </thead>
        <tbody>
          ${arms
            .map((a) => {
              const hit = ((a.tokens.cache_read / Math.max(1, a.tokens.fresh_input + a.tokens.cache_read)) * 100).toFixed(1);
              return `<tr>
                <td><strong>${esc(a.label)}</strong></td>
                <td>${esc(a.harness)} ${esc(a.harness_version)}<br/><code class="small">${esc(a.model)}</code></td>
                <td class="small">${esc(a.sandbox_mode)}</td>
                <td class="num">${a.steps}</td>
                <td class="num">${fmtNum(a.tokens.fresh_input, 0)}</td>
                <td class="num">${fmtNum(a.tokens.cache_read, 0)}</td>
                <td class="num">${fmtNum(a.tokens.output, 0)}</td>
                <td class="num"><span class="badge badge-pass">${hit}%</span></td>
                <td class="num"><strong>$${fmtNum(a.cost_usd_est, 4)}</strong></td>
              </tr>`;
            })
            .join("")}
        </tbody>
      </table>`;
  }

  function renderCompatMatrix() {
    const q = (document.getElementById("compat-search").value || "").toLowerCase().trim();
    const flt = document.getElementById("compat-filter").value;
    const entries = state.data.compatibility.entries || [];
    document.getElementById("compat-subtitle").textContent =
      `OS: ${state.data.compatibility.reference_os_build} · Updated: ${state.data.compatibility.updated_at}`;

    const rows = entries.filter((e) => {
      if (flt === "full" && e.wsl2_isolation_compat !== "full") return false;
      if (flt === "mirror-verified" && e.cc_switch_dual_track !== "mirror-verified") return false;
      if (flt === "windows-native" && e.recommended_track !== "windows-native") return false;
      if (!q) return true;
      return JSON.stringify(e).toLowerCase().includes(q);
    });

    const compatBadge = (v) =>
      v === "full"
        ? '<span class="badge badge-pass">Full (automount=false)</span>'
        : v === "conflict"
          ? '<span class="badge badge-fail">Conflict (/mnt/c)</span>'
          : '<span class="badge badge-warn">N/A</span>';

    const ccBadge = (v) =>
      v === "mirror-verified"
        ? '<span class="badge badge-pass">Dual-Track Verified</span>'
        : v === "native"
          ? '<span class="badge badge-info">Windows Native</span>'
          : '<span class="badge badge-warn">N/A</span>';

    document.getElementById("compat-table-wrap").innerHTML = `
      <table>
        <thead>
          <tr>
            <th>Harness &amp; Version</th>
            <th>Recommended Track</th>
            <th>WSL2 GUI Backend &amp; Isolation</th>
            <th>Sandbox (Win / WSL2)</th>
            <th>CC Switch</th>
            <th>Grade</th>
            <th>Verified Caveats</th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (e) => `<tr>
                <td><strong>${esc(e.harness_name)}</strong><br/><span class="muted small">${esc(e.tested_version)}</span></td>
                <td><span class="badge badge-info">${esc(e.recommended_track)}</span></td>
                <td>${compatBadge(e.wsl2_isolation_compat)}<div class="muted small" style="margin-top:4px">${esc(e.wsl2_gui_backend)}</div></td>
                <td class="small"><strong>Win:</strong> ${esc(e.win_sandbox)}<br/><strong>WSL2:</strong> ${esc(e.wsl2_sandbox)}</td>
                <td>${ccBadge(e.cc_switch_dual_track)}</td>
                <td><span class="badge badge-pass">${esc(e.evidence_grade)}</span></td>
                <td class="small muted">${esc(e.key_caveats || "")}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  function renderTimelineAndSkills() {
    const ms = state.data.timeline.milestones || [];
    document.getElementById("timeline-list").innerHTML = ms
      .slice()
      .reverse()
      .map(
        (m) => `
      <div class="tl-item">
        <div class="tl-head">
          <span class="tl-title">${esc(m.version)} · ${esc(m.title)}</span>
          <span class="badge badge-info">${esc(m.date)} · ${esc(m.stage)}</span>
        </div>
        <div class="small" style="color:var(--emerald);font-weight:600">${esc(m.key_metric)}</div>
        <ul>${m.highlights.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>
      </div>`
      )
      .join("");

    const skills = state.data.skills || [];
    document.getElementById("skills-list").innerHTML = skills
      .map(
        (s) => `
      <div class="skill-item">
        <div class="skill-item-head">
          <span class="skill-name">${esc(s.name)}</span>
          <span class="badge badge-pass">v${esc(s.version)} · ${s.lines} lines</span>
        </div>
        <div class="muted small">${esc(s.description)}</div>
      </div>`
      )
      .join("");
  }

  function renderEverything() {
    applyStaticI18n();
    renderKPIs();
    renderPlaybooks();
    renderSixHarnessTelemetry();
    renderFsChart();
    renderSpeedupsChart();
    renderShellChart();
    renderTier1();
    renderCompatMatrix();
    renderTimelineAndSkills();
  }

  function bindControls() {
    const t0Sel = document.getElementById("tier0-run-select");
    t0Sel.innerHTML = state.data.tier0_runs
      .map((r, i) => `<option value="${i}">${esc(r.recorded_at.slice(0, 10))} · ${esc(r.title.slice(0, 56))}</option>`)
      .join("");
    t0Sel.addEventListener("change", (e) => {
      state.selectedTier0Idx = Number(e.target.value);
      renderFsChart();
      renderShellChart();
    });

    const t1Sel = document.getElementById("tier1-run-select");
    t1Sel.innerHTML = state.data.tier1_runs
      .map((r, i) => `<option value="${i}">${esc(r.experiment_id)} (${esc(r.design_mode)})</option>`)
      .join("");
    t1Sel.addEventListener("change", (e) => {
      state.selectedTier1Idx = Number(e.target.value);
      renderTier1();
    });

    document.getElementById("playbook-prio-filter").addEventListener("change", (e) => {
      state.playbookPrio = e.target.value;
      renderPlaybooks();
    });

    const copyBtn = document.getElementById("copy-prompt-btn");
    copyBtn.addEventListener("click", async () => {
      const ta = document.getElementById("agent-prompt-preview");
      try {
        await navigator.clipboard.writeText(ta.value);
      } catch {
        ta.select();
        document.execCommand("copy");
      }
      copyBtn.classList.add("copied");
      copyBtn.textContent = T().copiedPromptBtn;
      setTimeout(() => {
        copyBtn.classList.remove("copied");
        copyBtn.textContent = T().copyPromptBtn;
      }, 2200);
    });

    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.fsScale = btn.dataset.scale;
        renderFsChart();
      });
    });

    document.getElementById("speedup-cat-filter").addEventListener("change", (e) => {
      state.speedupCat = e.target.value;
      renderSpeedupsChart();
    });

    document.getElementById("compat-search").addEventListener("input", renderCompatMatrix);
    document.getElementById("compat-filter").addEventListener("change", renderCompatMatrix);

    document.getElementById("lang-select").addEventListener("change", (e) => {
      state.lang = e.target.value;
      localStorage.setItem("wao_lang", state.lang);
      renderEverything();
    });

    document.getElementById("theme-toggle").addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", cur);
      renderEverything();
    });

    window.addEventListener("resize", () => {
      Object.values(state.charts).forEach((ch) => ch && ch.resize());
    });
  }

  async function boot() {
    if (window.__WAO_DATA__) {
      state.data = window.__WAO_DATA__;
    } else {
      const resp = await fetch("data/bundle.json");
      state.data = await resp.json();
    }
    bindControls();
    renderEverything();
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
