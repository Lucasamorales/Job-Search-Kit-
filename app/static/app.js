/* Job Search Kit: things every page does while work happens in the background.
   - A pressed button shows it is working, and a second press is ignored.
   - A running step on Set up shows a ticking clock, the wizard's lines and what Claude is doing now.
   - Notifications slide in when something finishes or a new version is out (GET /api/notices). */
(() => {
  // ---------- buttons that are working ----------
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method.toLowerCase() !== "post") return;
    if (form.dataset.sent) { event.preventDefault(); return; } // a second press while the first is on its way
    form.dataset.sent = "1";
    const button = event.submitter;
    if (button) { button.classList.add("is-working"); button.setAttribute("aria-busy", "true"); }
    document.body.classList.add("is-sending");
  });
  // Back/forward can restore a page from memory with the "working" look still on it.
  window.addEventListener("pageshow", () => {
    document.body.classList.remove("is-sending");
    document.querySelectorAll("form[data-sent]").forEach((f) => delete f.dataset.sent);
    document.querySelectorAll(".is-working").forEach((b) => { b.classList.remove("is-working"); b.removeAttribute("aria-busy"); });
  });

  // ---------- Copy buttons (form answers, message drafts) ----------
  async function toClipboard(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* older engines: fall back */ }
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    const done = document.execCommand("copy");
    area.remove();
    return done;
  }
  document.addEventListener("click", async (event) => {
    const button = event.target instanceof Element && event.target.closest("button.copy");
    if (!button) return;
    const label = button.dataset.label || button.textContent;
    button.dataset.label = label;
    const copied = await toClipboard(button.dataset.copy || "");
    button.textContent = copied ? "Copied ✓" : "Select and copy it";
    button.classList.toggle("copied", copied);
    clearTimeout(button._reset);
    button._reset = setTimeout(() => { button.textContent = label; button.classList.remove("copied"); }, 1800);
  });

  // ---------- a step that is running ----------
  const LORE = {
    "profile-build": [
      "The wizard unrolls your scrolls…",
      "Copying your deeds into the great ledger…",
      "Weighing your skills on the brass scales…",
      "Choosing which quests suit you…",
      "Inking the questions only you can answer…",
    ],
    "profile-finish": ["Weaving your answers into your profile…", "Sealing the ledger with fresh wax…"],
    check: ["Inspecting the tools on the workbench…", "Testing the wards around your mail…", "Counting the candles…"],
    "test-search": [
      "Sending scouts to the job boards…",
      "Reading the notices pinned in every town square…",
      "Weighing each posting against your profile…",
      "Sorting the worthy from the rest…",
    ],
    schedule: ["Setting a candle to burn each morning…"],
    unschedule: ["Snuffing the morning candle…"],
  };
  const panel = document.querySelector("[data-working]");
  if (panel) {
    const kind = panel.dataset.working;
    const started = new Date(panel.dataset.started);
    const elapsed = panel.querySelector("[data-elapsed]");
    const lore = panel.querySelector("[data-lore]");
    const doing = panel.querySelector("[data-activity]");
    const lines = LORE[kind] || ["The wizard is at work…"];
    let line = 0;
    const tick = () => {
      const seconds = Math.max(0, Math.round((Date.now() - started) / 1000));
      const m = Math.floor(seconds / 60), s = String(seconds % 60).padStart(2, "0");
      if (!Number.isNaN(seconds)) elapsed.textContent = `${m}:${s} so far`;
    };
    const turn = () => { lore.textContent = lines[line % lines.length]; line += 1; };
    tick(); turn();
    setInterval(tick, 1000);
    setInterval(turn, 6000);
    const follow = async () => {
      try {
        const now = await (await fetch("/api/activity", { headers: { Accept: "application/json" } })).json();
        if (now.busy === kind && now.latest) {
          doing.textContent = now.latest;
          if (now.actions) {
            const count = document.createElement("span");
            count.className = "muted";
            count.textContent = ` · step ${now.actions}`;
            doing.append(count);
          }
        }
      } catch (e) { /* the app is busy or restarting: the next check catches up */ }
      setTimeout(follow, 2000);
    };
    setTimeout(follow, 1500);
  }

  // ---------- notifications ----------
  const SEEN = "jsk-seen-notices";
  const shelf = document.createElement("div");
  shelf.className = "toasts";
  shelf.setAttribute("aria-live", "polite");
  document.body.append(shelf);
  const readSeen = () => { try { return JSON.parse(localStorage.getItem(SEEN) || "null"); } catch (e) { return null; } };
  const writeSeen = (ids) => { try { localStorage.setItem(SEEN, JSON.stringify(ids.slice(-200))); } catch (e) { /* private mode */ } };

  function show(n) {
    const toast = document.createElement(n.link ? "a" : "div");
    toast.className = `toast ${n.tone || "ok"}`;
    if (n.link) {
      toast.href = n.link;
      if (n.external) { toast.target = "_blank"; toast.rel = "noopener noreferrer"; }
    }
    toast.innerHTML = '<span class="toast-icon" aria-hidden="true"></span><span class="toast-text"><span class="toast-title"></span><span class="toast-body"></span></span><button type="button" class="toast-close" aria-label="Dismiss">×</button>';
    toast.querySelector(".toast-title").textContent = n.title;
    toast.querySelector(".toast-body").textContent = n.body || "";
    const close = () => { toast.classList.add("leaving"); setTimeout(() => toast.remove(), 300); };
    toast.querySelector(".toast-close").addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); close(); });
    shelf.append(toast);
    while (shelf.children.length > 3) shelf.firstElementChild.remove();
    setTimeout(close, n.sticky ? 20000 : 9000);
  }

  async function poll() {
    if (document.visibilityState === "visible") {
      try {
        const notices = await (await fetch("/api/notices", { headers: { Accept: "application/json" } })).json();
        let seen = readSeen();
        if (seen === null) {
          // First time in this app window: what already happened is not news, but a new version is.
          seen = notices.filter((n) => !n.sticky).map((n) => n.id);
        }
        const fresh = notices.filter((n) => !seen.includes(n.id));
        fresh.forEach(show);
        writeSeen([...seen, ...fresh.map((n) => n.id)]);
        // How many checks this page has finished (tests wait on it instead of a timer).
        document.body.dataset.noticeChecks = String(Number(document.body.dataset.noticeChecks || 0) + 1);
      } catch (e) { /* closed or restarting: try again later */ }
    }
    setTimeout(poll, 5000);
  }
  poll();
})();
