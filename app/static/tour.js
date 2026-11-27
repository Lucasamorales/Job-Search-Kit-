/* Guided tour for Job Search Kit — "The Wizard".
   Built on the hooks in docs/TUTORIAL-HOOKS.md: mounts in #tour-root, reads data-page,
   points at [data-tour="..."] anchors, remembers what was seen in localStorage.
   base.html already loads this file (defer) when it exists. Styles live in style.css (.tour-*). */
(() => {
  const root = document.getElementById("tour-root");
  if (!root) return;
  const page = root.dataset.page || document.body.dataset.page;
  const base = document.currentScript ? new URL(".", document.currentScript.src).href : "/static/";
  const SEEN_KEY = "jsk-tour-seen";

  const TOURS = {
    setup: [
      { a: "setup-complete", t: "All set", b: "The daily search is on. Each day, open To Apply, apply to the jobs you like, and press Applied or Skip." },
      { a: "@current", t: "Your next step", b: "Do the steps once, in order. Each one turns green when it's done. Long steps run in the background and this page updates by itself." },
      { a: "setup-daily", t: "Start the daily search", b: "The last step. Once it is on, the kit searches every day and writes a CV and cover letter for each good match. It never applies or sends anything for you." },
    ],
    overview: [
      { a: "overview-counts", t: "Your scoreboard", b: "These four counts sum up your search: drafts waiting for you, applications sent, interviews and offers, and closed or skipped jobs. Click the first one to open To Apply." },
      { a: "overview-best-matches", t: "Best matches waiting", b: "Your top drafts, highest score first. The score is how well the job fits your profile. Each card says what to do next; click a name to open the job." },
      { a: "overview-sync", t: "Update spreadsheet", b: "Copies everything into your Excel tracker. Close the spreadsheet first, or the update cannot save." },
    ],
    "to-apply": [
      { a: "to-apply-list", t: "Prepared applications", b: "Every draft waiting for you, best match first. Apply on the company's site, then mark it here." },
      { a: "to-apply-filters", t: "Find a job", b: "Search by company or job title, keep only one site or the best scores, or change the order. Long lists come in pages of ten." },
      { a: "job-what-to-do", t: "What to do", b: "The next step for this job, including anything that needs you, like creating an account or recording a video." },
      { a: "job-cv", t: "Your files", b: "The posting, the CV and cover letter written for this job, and ready answers for the application form." },
      { a: "job-mark-applied", t: "Applied or Skip", b: "After applying, press Applied. Not interested? Press Skip. Either way the job leaves this list and the tracker is updated." },
    ],
    applications: [
      { a: "applications-list", t: "Every application", b: "Everything prepared or sent, with its status and the date you applied." },
      { a: "applications-filters", t: "Find an application", b: "Search by company or job title, or show only one status, like your interviews." },
      { a: "application-status", t: "Change the status", b: "When you hear back, pick the new status and press Save. Interviews and offers are counted on the Overview." },
    ],
    runs: [
      { a: "runs-list", t: "Every daily search", b: "Newest first, with how many jobs were found, scored and drafted. A short note explains a partial run." },
      { a: "runs-open-log", t: "Read the log", b: "Open a log to see the full report of that run." },
    ],
    settings: [
      { a: "settings-about", t: "About you", b: "Only used to fill in application forms. Leave a box blank and you answer that question yourself." },
      { a: "settings-sites", t: "Job sites", b: "Tick the sites to search. Hover a site to see what it covers. Add any other site below, one per line." },
      { a: "settings-save", t: "Save", b: "Nothing changes until you press Save. If an answer cannot be used, it is marked in red." },
      { a: "settings-spreadsheet-sync", t: "Spreadsheet", b: "Copies everything into your tracker right now, without waiting for the next run." },
    ],
  };

  // Pages that send a new user to Set up add ?first=<page>; the wizard says why.
  const FIRST = {
    overview: "The Overview",
    "to-apply": "To Apply",
    applications: "Applications",
    runs: "Runs",
  };

  let steps = [];
  let i = -1;
  let lit = null;
  const el = (tag, cls, html) => { const n = document.createElement(tag); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };

  const help = el("button", "tour-help", "?");
  help.type = "button";
  help.title = "Ask the wizard about this page";
  help.setAttribute("aria-label", "Tutorial for this page");
  const dim = el("div", "tour-dim");
  const dialog = el("div", "tour-dialog");
  dialog.setAttribute("role", "dialog");
  dialog.setAttribute("aria-label", "Tutorial");
  dialog.innerHTML = `
    <div class="tour-portrait"><img src="${base}img/wizard.png" alt="The Wizard"><span class="tour-name">The Wizard</span></div>
    <div class="tour-box">
      <div><span class="tour-title"></span><span class="tour-count"></span></div>
      <p class="tour-body"></p>
      <div class="tour-bar">
        <div class="tour-dots"></div>
        <button type="button" class="tour-close">Close</button>
        <button type="button" class="tour-back">Back</button>
        <button type="button" class="tour-next">Continue</button>
      </div>
    </div>`;
  const $ = (s) => dialog.querySelector(s);

  function resolve(list, state) {
    return list
      .map((s) => {
        let anchor = s.a;
        if (anchor === "@current") anchor = state && state.current ? `setup-${state.current}` : null;
        const node = anchor && document.querySelector(`[data-tour="${anchor}"]`);
        return node ? { ...s, node } : null;
      })
      .filter(Boolean);
  }

  function show() {
    if (lit) lit.classList.remove("tour-lit");
    if (i < 0 || i >= steps.length) { close(); return; }
    const s = steps[i];
    lit = s.node;
    lit.classList.add("tour-lit");
    $(".tour-title").textContent = s.t;
    $(".tour-count").textContent = `${i + 1} / ${steps.length}`;
    $(".tour-body").textContent = s.b;
    $(".tour-dots").innerHTML = steps.map((_, j) => `<span class="${j === i ? "on" : ""}"></span>`).join("");
    $(".tour-back").hidden = i === 0;
    $(".tour-next").textContent = i === steps.length - 1 ? "Farewell" : "Continue";
    if (!dim.isConnected) { root.append(dim, dialog); }
    const top = lit.getBoundingClientRect().top + window.scrollY - 110;
    window.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
    $(".tour-next").focus({ preventScroll: true });
  }
  function open() { if (!steps.length) return; i = 0; show(); }
  function close() { i = -1; if (lit) lit.classList.remove("tour-lit"); lit = null; dim.remove(); dialog.remove(); help.focus({ preventScroll: true }); }

  help.addEventListener("click", () => (i >= 0 ? close() : open()));
  dim.addEventListener("click", close);
  $(".tour-close").addEventListener("click", close);
  $(".tour-back").addEventListener("click", () => { i = Math.max(0, i - 1); show(); });
  $(".tour-next").addEventListener("click", () => { i += 1; show(); });
  document.addEventListener("keydown", (e) => {
    if (i < 0) return;
    if (e.key === "Escape") close();
    if (e.key === "ArrowRight") { i += 1; show(); }
    if (e.key === "ArrowLeft" && i > 0) { i -= 1; show(); }
  });

  async function start() {
    let state = null;
    if (page === "setup" && root.dataset.stateUrl) {
      try { state = await (await fetch(root.dataset.stateUrl, { headers: { Accept: "application/json" } })).json(); } catch (e) { state = null; }
    }
    steps = resolve(TOURS[page] || [], state);
    const first = page === "setup" && FIRST[new URLSearchParams(location.search).get("first")];
    if (first) {
      const why = resolve([{ a: "@current", t: "Set up comes first",
        b: `${first} fills up with your jobs once the kit knows who you are and what you're looking for. Finish the steps on this page first, starting with the one I'm pointing at.` }], state);
      steps = [...why, ...steps.filter((s) => !why.some((w) => w.node === s.node))];
    }
    if (!steps.length) return;
    root.append(help);
    if (first) { open(); return; }
    let seen = {};
    try { seen = JSON.parse(localStorage.getItem(SEEN_KEY) || "{}"); } catch (e) { seen = {}; }
    if (!seen[page]) {
      seen[page] = 1;
      try { localStorage.setItem(SEEN_KEY, JSON.stringify(seen)); } catch (e) { /* private mode */ }
      open();
    }
  }
  start();
})();
