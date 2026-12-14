(() => {
  "use strict";

  const state = {
    isLocalServer: false,
    leaderboard: null,
    submissions: [],
    problemsCatalog: [],
    activeTab: "leaderboard",
  };

  const els = {
    modeBadge: document.getElementById("modeBadge"),
    downloadExcelBtn: document.getElementById("downloadExcelBtn"),
    uploadPanel: document.getElementById("uploadPanel"),
    uploadForm: document.getElementById("uploadForm"),
    excelFileInput: document.getElementById("excelFileInput"),
    uploadSubmitBtn: document.getElementById("uploadSubmitBtn"),
    uploadStatus: document.getElementById("uploadStatus"),
    errorBanner: document.getElementById("errorBanner"),
    errorText: document.getElementById("errorText"),
    kpiUsers: document.getElementById("kpiUsers"),
    kpiSubmissions: document.getElementById("kpiSubmissions"),
    kpiAcRate: document.getElementById("kpiAcRate"),
    kpiProblems: document.getElementById("kpiProblems"),
    generatedAtText: document.getElementById("generatedAtText"),
    refreshBtn: document.getElementById("refreshBtn"),
    tabLeaderboard: document.getElementById("tabLeaderboard"),
    tabSubmissions: document.getElementById("tabSubmissions"),
    tabProblems: document.getElementById("tabProblems"),
    viewLeaderboard: document.getElementById("viewLeaderboard"),
    viewSubmissions: document.getElementById("viewSubmissions"),
    viewProblems: document.getElementById("viewProblems"),
    createProblemCard: document.getElementById("createProblemCard"),
    createProblemForm: document.getElementById("createProblemForm"),
    probIdInput: document.getElementById("probIdInput"),
    probTitleInput: document.getElementById("probTitleInput"),
    probTimeInput: document.getElementById("probTimeInput"),
    probMemInput: document.getElementById("probMemInput"),
    probScoreInput: document.getElementById("probScoreInput"),
    probScoringSelect: document.getElementById("probScoringSelect"),
    probCheckerSelect: document.getElementById("probCheckerSelect"),
    probEpsilonWrap: document.getElementById("probEpsilonWrap"),
    probEpsilonInput: document.getElementById("probEpsilonInput"),
    zipUploadPane: document.getElementById("zipUploadPane"),
    probTestsZipInput: document.getElementById("probTestsZipInput"),
    inlineTestsPane: document.getElementById("inlineTestsPane"),
    inlineTestsList: document.getElementById("inlineTestsList"),
    addInlineTestBtn: document.getElementById("addInlineTestBtn"),
    probPushGithubCheck: document.getElementById("probPushGithubCheck"),
    probSubmitBtn: document.getElementById("probSubmitBtn"),
    probFormStatus: document.getElementById("probFormStatus"),
    problemsEmpty: document.getElementById("problemsEmpty"),
    problemsTableWrap: document.getElementById("problemsTableWrap"),
    problemsBody: document.getElementById("problemsBody"),
    searchUserInput: document.getElementById("searchUserInput"),
    groupFilterSelect: document.getElementById("groupFilterSelect"),
    sortLeaderboardSelect: document.getElementById("sortLeaderboardSelect"),
    leaderboardLoading: document.getElementById("leaderboardLoading"),
    leaderboardEmpty: document.getElementById("leaderboardEmpty"),
    leaderboardTableWrap: document.getElementById("leaderboardTableWrap"),
    leaderboardHead: document.getElementById("leaderboardHead"),
    leaderboardBody: document.getElementById("leaderboardBody"),
    subSearchInput: document.getElementById("subSearchInput"),
    verdictFilterSelect: document.getElementById("verdictFilterSelect"),
    problemFilterSelect: document.getElementById("problemFilterSelect"),
    submissionsEmpty: document.getElementById("submissionsEmpty"),
    submissionsTableWrap: document.getElementById("submissionsTableWrap"),
    submissionsBody: document.getElementById("submissionsBody"),
    detailModal: document.getElementById("detailModal"),
    modalTitle: document.getElementById("modalTitle"),
    modalSubtitle: document.getElementById("modalSubtitle"),
    modalBody: document.getElementById("modalBody"),
    modalCloseBtn: document.getElementById("modalCloseBtn"),
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function verdictChipClass(verdict, score) {
    if (verdict === "AC") return "chip chip-ac";
    if (Number(score) > 0) return "chip chip-partial";
    return "chip chip-fail";
  }

  function formatDate(isoStr) {
    if (!isoStr) return "-";
    return isoStr.replace("T", " ").replace("Z", " UTC");
  }

  async function detectServerMode() {
    try {
      const resp = await fetch("/api/health", { cache: "no-store" });
      if (resp.ok) {
        const info = await resp.json();
        if (info && info.status === "ok") {
          state.isLocalServer = true;
          els.modeBadge.textContent = "Local Server";
          els.modeBadge.classList.add("live");
          els.uploadPanel.classList.remove("hidden");
          els.createProblemCard.classList.remove("hidden");
          els.downloadExcelBtn.href = "/api/download/summary.xlsx";
          return;
        }
      }
    } catch (_) {
      // Static mode (GitHub Pages or file server without API)
    }
    state.isLocalServer = false;
    els.modeBadge.textContent = "GitHub Pages";
    els.modeBadge.classList.remove("live");
    els.uploadPanel.classList.add("hidden");
    els.createProblemCard.classList.add("hidden");
    els.downloadExcelBtn.href = "./data/summary_by_user.xlsx";
  }

  async function fetchData() {
    els.errorBanner.classList.add("hidden");
    const lbUrl = state.isLocalServer ? "/api/leaderboard" : "./data/leaderboard.json";
    const subUrl = state.isLocalServer ? "/api/submissions" : "./data/submissions.json";

    try {
      const requests = [
        fetch(lbUrl, { cache: "no-store" }),
        fetch(subUrl, { cache: "no-store" }),
      ];
      if (state.isLocalServer) {
        requests.push(fetch("/api/problems", { cache: "no-store" }));
      }
      const [lbResp, subResp, probResp] = await Promise.all(requests);
      if (!lbResp.ok) {
        throw new Error(`HTTP ${lbResp.status} khi tải ${lbUrl}`);
      }
      state.leaderboard = await lbResp.json();
      state.submissions = subResp.ok ? await subResp.json() : [];
      state.problemsCatalog = probResp && probResp.ok ? await probResp.json() : [];
      populateFilterOptions();
      renderAll();
    } catch (err) {
      els.leaderboardLoading.classList.add("hidden");
      els.errorText.textContent = " " + (err && err.message ? err.message : "Không đọc được JSON kết quả.");
      els.errorBanner.classList.remove("hidden");
    }
  }

  function populateFilterOptions() {
    const users = (state.leaderboard && state.leaderboard.users) || [];
    const problems = (state.leaderboard && state.leaderboard.problems) || [];

    const prevGroup = els.groupFilterSelect.value;
    const groups = Array.from(new Set(users.map((u) => u.group).filter(Boolean))).sort();
    clearNode(els.groupFilterSelect);
    els.groupFilterSelect.appendChild(el("option", "", "Tất cả lớp")).value = "ALL";
    groups.forEach((g) => {
      const opt = el("option", "", g);
      opt.value = g;
      els.groupFilterSelect.appendChild(opt);
    });
    if (groups.includes(prevGroup)) {
      els.groupFilterSelect.value = prevGroup;
    }

    const prevProb = els.problemFilterSelect.value;
    clearNode(els.problemFilterSelect);
    els.problemFilterSelect.appendChild(el("option", "", "Tất cả bài tập")).value = "ALL";
    problems.forEach((p) => {
      const opt = el("option", "", `${p.problem_id} - ${p.title}`);
      opt.value = p.problem_id;
      els.problemFilterSelect.appendChild(opt);
    });
    if (problems.some((p) => p.problem_id === prevProb)) {
      els.problemFilterSelect.value = prevProb;
    }
  }

  function renderOverview() {
    const ov = (state.leaderboard && state.leaderboard.overview) || {};
    els.kpiUsers.textContent = ov.total_users !== undefined ? String(ov.total_users) : "0";
    els.kpiSubmissions.textContent = ov.total_submissions !== undefined ? String(ov.total_submissions) : "0";
    els.kpiAcRate.textContent = ov.overall_ac_rate !== undefined ? `${ov.overall_ac_rate}%` : "0%";
    els.kpiProblems.textContent = ov.total_problems !== undefined ? String(ov.total_problems) : "0";
    els.generatedAtText.textContent = ov.generated_at ? `Cập nhật: ${formatDate(ov.generated_at)}` : "Chưa có dữ liệu";
  }

  function renderLeaderboard() {
    els.leaderboardLoading.classList.add("hidden");
    const lb = state.leaderboard || { problems: [], users: [] };
    const problems = lb.problems || [];
    const query = els.searchUserInput.value.trim().toLowerCase();
    const groupFilter = els.groupFilterSelect.value;
    const sortBy = els.sortLeaderboardSelect.value;

    let users = (lb.users || []).slice();
    if (query) {
      users = users.filter(
        (u) =>
          (u.user_id || "").toLowerCase().includes(query) ||
          (u.full_name || "").toLowerCase().includes(query)
      );
    }
    if (groupFilter !== "ALL") {
      users = users.filter((u) => (u.group || "") === groupFilter);
    }

    if (sortBy === "score_desc") {
      users.sort((a, b) => b.total_score - a.total_score || a.rank - b.rank);
    } else if (sortBy === "solved_desc") {
      users.sort((a, b) => b.solved_count - a.solved_count || b.total_score - a.total_score);
    } else if (sortBy === "name_asc") {
      users.sort((a, b) => (a.full_name || a.user_id).localeCompare(b.full_name || b.user_id));
    } else {
      users.sort((a, b) => a.rank - b.rank);
    }

    if (users.length === 0) {
      els.leaderboardTableWrap.classList.add("hidden");
      els.leaderboardEmpty.classList.remove("hidden");
      return;
    }

    els.leaderboardEmpty.classList.add("hidden");
    els.leaderboardTableWrap.classList.remove("hidden");

    clearNode(els.leaderboardHead);
    const headRow = el("tr");
    [
      { label: "Hạng", cls: "" },
      { label: "Thí sinh", cls: "" },
      { label: "Lớp", cls: "" },
      { label: "Tổng điểm", cls: "num" },
      { label: "Bài AC", cls: "num" },
      { label: "Tỉ lệ AC", cls: "num" },
      { label: "Thời gian (ms)", cls: "num" },
    ].forEach((col) => {
      headRow.appendChild(el("th", col.cls, col.label));
    });
    problems.forEach((p) => {
      const th = el("th", "num", p.problem_id);
      th.title = p.title;
      headRow.appendChild(th);
    });
    els.leaderboardHead.appendChild(headRow);

    clearNode(els.leaderboardBody);
    users.forEach((u) => {
      const tr = el("tr");
      tr.addEventListener("click", () => openUserModal(u));

      const tdRank = el("td");
      tdRank.appendChild(el("span", u.rank === 1 ? "rank-pill top1" : "rank-pill", `#${u.rank}`));
      tr.appendChild(tdRank);

      const tdUser = el("td");
      const box = el("div", "user-cell");
      box.appendChild(el("span", "user-name", u.full_name || u.user_id));
      box.appendChild(el("span", "user-id", u.user_id));
      tdUser.appendChild(box);
      tr.appendChild(tdUser);

      tr.appendChild(el("td", "", u.group || "-"));
      tr.appendChild(el("td", "num", `${u.total_score} / ${u.max_possible_score}`));
      tr.appendChild(el("td", "num", `${u.solved_count} (${u.total_submissions} nộp)`));
      tr.appendChild(el("td", "num", `${u.ac_rate}%`));
      tr.appendChild(el("td", "num", u.total_best_time_ms.toFixed(1)));

      problems.forEach((p) => {
        const td = el("td", "num");
        const pinfo = (u.problems || {})[p.problem_id];
        if (!pinfo) {
          td.appendChild(el("span", "chip chip-empty", "-"));
        } else {
          const cls = verdictChipClass(pinfo.best_verdict, pinfo.best_score);
          td.appendChild(el("span", cls, `${pinfo.best_score}`));
        }
        tr.appendChild(td);
      });

      els.leaderboardBody.appendChild(tr);
    });
  }

  function renderSubmissions() {
    const query = els.subSearchInput.value.trim().toLowerCase();
    const verdictFilter = els.verdictFilterSelect.value;
    const problemFilter = els.problemFilterSelect.value;

    let rows = (state.submissions || []).slice();
    if (query) {
      rows = rows.filter(
        (s) =>
          (s.submission_id || "").toLowerCase().includes(query) ||
          (s.user_id || "").toLowerCase().includes(query) ||
          (s.full_name || "").toLowerCase().includes(query)
      );
    }
    if (verdictFilter !== "ALL") {
      rows = rows.filter((s) => s.verdict === verdictFilter);
    }
    if (problemFilter !== "ALL") {
      rows = rows.filter((s) => s.problem_id === problemFilter);
    }

    if (rows.length === 0) {
      els.submissionsTableWrap.classList.add("hidden");
      els.submissionsEmpty.classList.remove("hidden");
      return;
    }

    els.submissionsEmpty.classList.add("hidden");
    els.submissionsTableWrap.classList.remove("hidden");
    clearNode(els.submissionsBody);

    rows.forEach((s) => {
      const tr = el("tr");
      tr.addEventListener("click", () => openSubmissionModal(s));

      tr.appendChild(el("td", "user-id", s.submission_id));

      const tdUser = el("td");
      const box = el("div", "user-cell");
      box.appendChild(el("span", "user-name", s.full_name || s.user_id));
      box.appendChild(el("span", "user-id", `${s.user_id}${s.group ? " - " + s.group : ""}`));
      tdUser.appendChild(box);
      tr.appendChild(tdUser);

      tr.appendChild(el("td", "", s.problem_id));
      tr.appendChild(el("td", "user-id", s.language));

      const tdVerdict = el("td");
      tdVerdict.appendChild(el("span", verdictChipClass(s.verdict, s.score), s.verdict));
      tr.appendChild(tdVerdict);

      tr.appendChild(el("td", "num", `${s.score} / ${s.max_score}`));
      tr.appendChild(el("td", "num", `${s.passed_tests}/${s.total_tests}`));
      tr.appendChild(el("td", "num", `${Number(s.max_time_ms || 0).toFixed(1)} ms`));
      tr.appendChild(el("td", "muted-text", s.batch_name || "-"));

      els.submissionsBody.appendChild(tr);
    });
  }

  function openUserModal(user) {
    els.modalTitle.textContent = `${user.full_name || user.user_id} (${user.user_id})`;
    els.modalSubtitle.textContent = `Hạng #${user.rank} | Lớp: ${user.group || "-"} | Tổng điểm: ${user.total_score}/${user.max_possible_score}`;
    clearNode(els.modalBody);

    const userSubs = (state.submissions || []).filter((s) => s.user_id === user.user_id);
    if (userSubs.length === 0) {
      els.modalBody.appendChild(el("p", "muted-text", "Không tìm thấy chi tiết bài nộp."));
    } else {
      const table = el("table", "data-table");
      const thead = el("thead");
      const hr = el("tr");
      ["Mã nộp", "Bài tập", "Ngôn ngữ", "Kết quả", "Điểm", "Test", "Thời gian"].forEach((h) =>
        hr.appendChild(el("th", "", h))
      );
      thead.appendChild(hr);
      table.appendChild(thead);

      const tbody = el("tbody");
      userSubs.forEach((s) => {
        const r = el("tr");
        r.addEventListener("click", () => openSubmissionModal(s));
        r.appendChild(el("td", "user-id", s.submission_id));
        r.appendChild(el("td", "", s.problem_id));
        r.appendChild(el("td", "user-id", s.language));
        const tdV = el("td");
        tdV.appendChild(el("span", verdictChipClass(s.verdict, s.score), s.verdict));
        r.appendChild(tdV);
        r.appendChild(el("td", "num", `${s.score}/${s.max_score}`));
        r.appendChild(el("td", "num", `${s.passed_tests}/${s.total_tests}`));
        r.appendChild(el("td", "num", `${Number(s.max_time_ms || 0).toFixed(1)} ms`));
        tbody.appendChild(r);
      });
      table.appendChild(tbody);
      els.modalBody.appendChild(table);
    }

    els.detailModal.classList.remove("hidden");
  }

  function openSubmissionModal(sub) {
    els.modalTitle.textContent = `${sub.submission_id} - ${sub.problem_id}`;
    els.modalSubtitle.textContent = `${sub.full_name || sub.user_id} (${sub.user_id}) | ${sub.language} | ${sub.verdict} | ${sub.score}/${sub.max_score} điểm`;
    clearNode(els.modalBody);

    if (sub.compile_output) {
      els.modalBody.appendChild(el("strong", "", "Thông báo biên dịch / hệ thống:"));
      els.modalBody.appendChild(el("pre", "code-block", sub.compile_output));
    }

    const tcs = sub.testcases || [];
    if (tcs.length > 0) {
      const table = el("table", "data-table");
      const thead = el("thead");
      const hr = el("tr");
      ["Test", "Kết quả", "Điểm", "Thời gian", "Chi tiết"].forEach((h) =>
        hr.appendChild(el("th", "", h))
      );
      thead.appendChild(hr);
      table.appendChild(thead);

      const tbody = el("tbody");
      tcs.forEach((tc) => {
        const r = el("tr");
        r.appendChild(el("td", "user-id", tc.test_id));
        const tdV = el("td");
        tdV.appendChild(el("span", verdictChipClass(tc.verdict, tc.score), tc.verdict));
        r.appendChild(tdV);
        r.appendChild(el("td", "num", `${tc.score}/${tc.max_score}`));
        r.appendChild(el("td", "num", `${Number(tc.time_ms || 0).toFixed(1)} ms`));
        r.appendChild(el("td", "muted-text", tc.message || "-"));
        tbody.appendChild(r);
      });
      table.appendChild(tbody);
      els.modalBody.appendChild(table);
    }

    els.detailModal.classList.remove("hidden");
  }

  function closeModal() {
    els.detailModal.classList.add("hidden");
  }

  function switchTab(tabName) {
    state.activeTab = tabName;
    const isLb = tabName === "leaderboard";
    const isSub = tabName === "submissions";
    const isProb = tabName === "problems";
    els.tabLeaderboard.classList.toggle("active", isLb);
    els.tabLeaderboard.setAttribute("aria-selected", String(isLb));
    els.tabSubmissions.classList.toggle("active", isSub);
    els.tabSubmissions.setAttribute("aria-selected", String(isSub));
    els.tabProblems.classList.toggle("active", isProb);
    els.tabProblems.setAttribute("aria-selected", String(isProb));
    els.viewLeaderboard.classList.toggle("hidden", !isLb);
    els.viewSubmissions.classList.toggle("hidden", !isSub);
    els.viewProblems.classList.toggle("hidden", !isProb);
  }

  function renderProblems() {
    const statsList = (state.leaderboard && state.leaderboard.problems) || [];
    const statsById = {};
    statsList.forEach((p) => {
      statsById[p.problem_id] = p;
    });
    const catalogById = {};
    (state.problemsCatalog || []).forEach((p) => {
      catalogById[p.problem_id] = p;
    });

    const allIds = Array.from(new Set([...Object.keys(statsById), ...Object.keys(catalogById)])).sort();
    if (allIds.length === 0) {
      els.problemsTableWrap.classList.add("hidden");
      els.problemsEmpty.classList.remove("hidden");
      return;
    }

    els.problemsEmpty.classList.add("hidden");
    els.problemsTableWrap.classList.remove("hidden");
    clearNode(els.problemsBody);

    allIds.forEach((pid) => {
      const stat = statsById[pid] || {};
      const cat = catalogById[pid] || {};
      const title = cat.title || stat.title || pid;
      const mode = String(cat.scoring_mode || stat.scoring_mode || "ioi").toUpperCase();
      const checker = cat.checker || stat.checker || "token";
      const tMs = cat.time_limit_ms || stat.time_limit_ms || 1000;
      const mMb = cat.memory_limit_mb || stat.memory_limit_mb || 256;
      const maxScore = cat.max_score !== undefined ? cat.max_score : (stat.max_score || 100);
      const testCount = cat.test_count !== undefined ? cat.test_count : "-";
      const totalSubs = stat.total_submissions !== undefined ? stat.total_submissions : 0;
      const acRate = stat.user_ac_rate !== undefined ? `${stat.user_ac_rate}%` : "0%";
      const hasStmt = Boolean(cat.has_statement || stat.has_statement);

      const tr = el("tr");
      const meta = { title, mode, checker, tMs, mMb, maxScore, testCount };
      tr.addEventListener("click", () => openProblemStatementModal(pid, meta));

      tr.appendChild(el("td", "user-id", pid));
      tr.appendChild(el("td", "user-name", title));
      tr.appendChild(el("td", "", mode));
      tr.appendChild(el("td", "user-id", checker));
      tr.appendChild(el("td", "num", `${tMs}ms / ${mMb}MB`));
      tr.appendChild(el("td", "num", String(testCount)));
      tr.appendChild(el("td", "num", String(maxScore)));
      tr.appendChild(el("td", "num", String(totalSubs)));
      tr.appendChild(el("td", "num", acRate));

      const tdStmt = el("td");
      tdStmt.appendChild(
        el("span", hasStmt ? "chip chip-ac" : "chip chip-empty", hasStmt ? "Xem đề" : "Chưa có đề")
      );
      tr.appendChild(tdStmt);

      els.problemsBody.appendChild(tr);
    });
  }

  function appendFormattedInline(parent, text) {
    const parts = String(text).split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
    parts.forEach((part) => {
      if (!part) return;
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        parent.appendChild(el("code", "inline-code", part.slice(1, -1)));
      } else if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
        parent.appendChild(el("strong", "", part.slice(2, -2)));
      } else {
        parent.appendChild(document.createTextNode(part));
      }
    });
  }

  function renderMarkdownSafe(mdText) {
    const wrap = el("div", "statement-view");
    const lines = String(mdText).replace(/\r\n/g, "\n").split("\n");
    let inCode = false;
    let codeLines = [];
    let listNode = null;

    const flushList = () => {
      if (listNode) {
        wrap.appendChild(listNode);
        listNode = null;
      }
    };

    lines.forEach((line) => {
      if (line.trim().startsWith("```")) {
        flushList();
        if (!inCode) {
          inCode = true;
          codeLines = [];
        } else {
          wrap.appendChild(el("pre", "code-block", codeLines.join("\n")));
          inCode = false;
          codeLines = [];
        }
        return;
      }
      if (inCode) {
        codeLines.push(line);
        return;
      }

      const trimmed = line.trim();
      if (!trimmed) {
        flushList();
        return;
      }
      if (trimmed.startsWith("### ")) {
        flushList();
        const h = el("h3");
        appendFormattedInline(h, trimmed.slice(4));
        wrap.appendChild(h);
        return;
      }
      if (trimmed.startsWith("## ")) {
        flushList();
        const h = el("h2");
        appendFormattedInline(h, trimmed.slice(3));
        wrap.appendChild(h);
        return;
      }
      if (trimmed.startsWith("# ")) {
        flushList();
        const h = el("h1");
        appendFormattedInline(h, trimmed.slice(2));
        wrap.appendChild(h);
        return;
      }
      if (/^[-*]\s+/.test(trimmed)) {
        if (!listNode) listNode = el("ul");
        const li = el("li");
        appendFormattedInline(li, trimmed.replace(/^[-*]\s+/, ""));
        listNode.appendChild(li);
        return;
      }
      flushList();
      const p = el("p");
      appendFormattedInline(p, trimmed);
      wrap.appendChild(p);
    });
    flushList();
    return wrap;
  }

  async function openProblemStatementModal(pid, meta) {
    els.modalTitle.textContent = `${pid} - ${meta.title || pid}`;
    els.modalSubtitle.textContent =
      `Giới hạn: ${meta.tMs} ms / ${meta.mMb} MB | Điểm tối đa: ${meta.maxScore} | ${meta.mode} (${meta.checker}) | ${meta.testCount} test`;
    clearNode(els.modalBody);
    els.modalBody.appendChild(el("p", "muted-text", "Đang tải nội dung đề bài..."));
    els.detailModal.classList.remove("hidden");

    try {
      const resp = await fetch(`./data/statements/${encodeURIComponent(pid)}.md`, { cache: "no-store" });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const md = await resp.text();
      clearNode(els.modalBody);
      els.modalBody.appendChild(renderMarkdownSafe(md));
    } catch (_) {
      clearNode(els.modalBody);
      els.modalBody.appendChild(
        el("p", "muted-text", "Bài tập này chưa có file đề bài tiếng Việt (statement.md).")
      );
    }
  }

  function renderAll() {
    renderOverview();
    renderLeaderboard();
    renderSubmissions();
    renderProblems();
  }

  function addInlineTestRow(initialIn = "", initialOut = "") {
    const row = el("div", "inline-test-row");
    const inArea = el("textarea", "code-textarea");
    inArea.placeholder = "Input test...";
    inArea.value = initialIn;

    const outArea = el("textarea", "code-textarea");
    outArea.placeholder = "Output mong đợi...";
    outArea.value = initialOut;

    const delBtn = el("button", "btn btn-secondary", "Xóa");
    delBtn.type = "button";
    delBtn.addEventListener("click", () => {
      if (els.inlineTestsList.children.length > 1) {
        row.remove();
      }
    });

    row.appendChild(inArea);
    row.appendChild(outArea);
    row.appendChild(delBtn);
    els.inlineTestsList.appendChild(row);
  }

  function getSelectedTestSourceMode() {
    const checked = document.querySelector('input[name="testSourceMode"]:checked');
    return checked ? checked.value : "zip";
  }

  function updateTestSourceModeUI() {
    const mode = getSelectedTestSourceMode();
    els.zipUploadPane.classList.toggle("hidden", mode !== "zip");
    els.inlineTestsPane.classList.toggle("hidden", mode !== "inline");
  }

  async function handleCreateProblemSubmit(event) {
    event.preventDefault();
    els.probFormStatus.classList.remove("hidden", "error");
    els.probFormStatus.textContent = "Đang lưu bài tập và bộ test...";
    els.probSubmitBtn.disabled = true;

    try {
      const payload = {
        problem_id: els.probIdInput.value.trim(),
        title: els.probTitleInput.value.trim(),
        time_limit_ms: Number(els.probTimeInput.value || 1000),
        memory_limit_mb: Number(els.probMemInput.value || 256),
        max_score: Number(els.probScoreInput.value || 100),
        scoring_mode: els.probScoringSelect.value,
        checker: els.probCheckerSelect.value,
        float_epsilon: Number(els.probEpsilonInput.value || 0.0001),
        push_to_github: Boolean(els.probPushGithubCheck.checked),
      };

      const mode = getSelectedTestSourceMode();
      if (mode === "zip") {
        const zipFile = els.probTestsZipInput.files && els.probTestsZipInput.files[0];
        if (!zipFile) {
          throw new Error("Hãy chọn file .zip chứa bộ test.");
        }
        payload.tests_zip_base64 = await fileToBase64(zipFile);
      } else {
        const rows = Array.from(els.inlineTestsList.querySelectorAll(".inline-test-row"));
        payload.inline_tests = rows.map((r) => {
          const areas = r.querySelectorAll("textarea");
          return {
            input: areas[0] ? areas[0].value : "",
            output: areas[1] ? areas[1].value : "",
          };
        });
      }

      const resp = await fetch("/api/problems", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await resp.json();
      if (!resp.ok) {
        throw new Error(result.error || `HTTP ${resp.status}`);
      }

      const prob = result.problem || {};
      const pushMsg = result.pushed ? ` và đã push lên GitHub (${result.commit_sha}).` : ".";
      els.probFormStatus.textContent = `Đã lưu bài ${prob.problem_id} (${prob.test_count} test)${pushMsg}`;
      els.probTestsZipInput.value = "";
      await fetchData();
    } catch (err) {
      els.probFormStatus.classList.add("error");
      els.probFormStatus.textContent = `Lỗi tạo bài: ${err.message}`;
    } finally {
      els.probSubmitBtn.disabled = false;
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const bytes = new Uint8Array(reader.result);
        let binary = "";
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
          binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        resolve(btoa(binary));
      };
      reader.onerror = () => reject(reader.error || new Error("Không đọc được file."));
      reader.readAsArrayBuffer(file);
    });
  }

  async function handleUploadSubmit(event) {
    event.preventDefault();
    const file = els.excelFileInput.files && els.excelFileInput.files[0];
    if (!file) return;

    els.uploadSubmitBtn.disabled = true;
    els.uploadStatus.classList.remove("hidden", "error");
    els.uploadStatus.textContent = "Đang tải lên và chấm bài...";

    try {
      const b64 = await fileToBase64(file);
      const resp = await fetch("/api/submit-excel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename: file.name,
          content_base64: b64,
        }),
      });
      const result = await resp.json();
      if (!resp.ok) {
        throw new Error(result.error || `HTTP ${resp.status}`);
      }
      els.uploadStatus.textContent =
        `Đã chấm xong đợt '${result.batch_file}': ${result.newly_graded} bài mới, tổng ${result.total_submissions} bài nộp.`;
      els.excelFileInput.value = "";
      await fetchData();
    } catch (err) {
      els.uploadStatus.classList.add("error");
      els.uploadStatus.textContent = `Lỗi chấm bài: ${err.message}`;
    } finally {
      els.uploadSubmitBtn.disabled = false;
    }
  }

  function bindEvents() {
    els.tabLeaderboard.addEventListener("click", () => switchTab("leaderboard"));
    els.tabSubmissions.addEventListener("click", () => switchTab("submissions"));
    els.tabProblems.addEventListener("click", () => switchTab("problems"));
    els.refreshBtn.addEventListener("click", fetchData);

    els.searchUserInput.addEventListener("input", renderLeaderboard);
    els.groupFilterSelect.addEventListener("change", renderLeaderboard);
    els.sortLeaderboardSelect.addEventListener("change", renderLeaderboard);

    els.subSearchInput.addEventListener("input", renderSubmissions);
    els.verdictFilterSelect.addEventListener("change", renderSubmissions);
    els.problemFilterSelect.addEventListener("change", renderSubmissions);

    els.uploadForm.addEventListener("submit", handleUploadSubmit);
    els.createProblemForm.addEventListener("submit", handleCreateProblemSubmit);
    els.probCheckerSelect.addEventListener("change", () => {
      els.probEpsilonWrap.classList.toggle("hidden", els.probCheckerSelect.value !== "float");
    });
    document.querySelectorAll('input[name="testSourceMode"]').forEach((radio) => {
      radio.addEventListener("change", updateTestSourceModeUI);
    });
    els.addInlineTestBtn.addEventListener("click", () => addInlineTestRow("", ""));
    addInlineTestRow("", "");

    els.modalCloseBtn.addEventListener("click", closeModal);
    els.detailModal.addEventListener("click", (e) => {
      if (e.target === els.detailModal) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !els.detailModal.classList.contains("hidden")) {
        closeModal();
      }
    });
  }

  async function init() {
    bindEvents();
    await detectServerMode();
    await fetchData();
  }

  init();
})();
