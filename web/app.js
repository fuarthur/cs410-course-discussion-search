"use strict";

const get = id => document.getElementById(id);
const methods = {
  passage: "Answer passages",
  bm25: "BM25",
  tfidf: "TF-IDF",
  semantic: "Semantic",
  hybrid: "Hybrid"
};
const views = {
  search: [
    "Course Discussion ", "Search",
    "Find an earlier CS50 question and the reply that addresses it."
  ],
  compare: [
    "Compare ", "rankings", "Run the same query through two methods and inspect what changes."
  ],
  benchmark: [
    "Evaluate ", "retrieval",
    "Explore recorded rankings against written judgments and independently linked questions and answers."
  ],
};
const field = get("query");
let state = {
  view: "search",
  q: "",
  method: "passage",
  right: "semantic",
  caseId: "Q15",
  dupId: "",
  dupMethod: "passage"
};
let requestNumber = 0;
let controller;
let benchmark;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className)
    node.className = className;
  if (text !== undefined && text !== null)
    node.textContent = text;
  return node;
}
function action(text, handler, style = "secondary") {
  const button = el("button", style, text);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}
function link(label, url, host = "cs50.stackexchange.com") {
  try {
    const target = new URL(url);
    if (target.protocol !== "https:" || target.hostname !== host)
      throw new Error();
    const a = el("a", null, label);
    a.href = target.href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  } catch {
    return el("span", null, label);
  }
}
function methodOptions(select) {
  for (const [value, label] of Object.entries(methods)) select.add(new Option(label, value));
}
function fmt(n, digits = 3) {
  return typeof n === "number" && Number.isFinite(n) ? n.toFixed(digits) : "—";
}
function safeKey(map, key, fallback) {
  return Object.hasOwn(map, key) ? key : fallback;
}
function parseLocation() {
  const url = new URL(window.location.href);
  const params =
      url.protocol === "file:" ? new URLSearchParams(url.hash.slice(1)) : url.searchParams;
  const view = safeKey(views, params.get("view"), "search");
  const method = safeKey(methods, params.get("method"), view === "compare" ? "bm25" : "passage");
  let right = safeKey(methods, params.get("right"), "semantic");
  if (method === right)
    right = method === "bm25" ? "semantic" : "bm25";
  return {
    view,
    method,
    right,
    q: (params.get("q") || "").trim().slice(0, 400),
    caseId: params.get("case") || "Q15",
    dupId: params.get("duplicate") || "",
    dupMethod: safeKey(methods, params.get("duplicate_method"), "passage")
  };
}
function setState(changes, {push = true} = {}) {
  state = {...state, ...changes};
  if (state.right === state.method)
    state.right = state.method === "semantic" ? "bm25" : "semantic";
  if (push) {
    const params = new URLSearchParams({view: state.view, method: state.method});
    if (state.q)
      params.set("q", state.q);
    if (state.view === "compare")
      params.set("right", state.right);
    if (state.view === "benchmark") {
      params.set("case", state.caseId);
      if (state.dupId) {
        params.set("duplicate", state.dupId);
        params.set("duplicate_method", state.dupMethod);
      }
    }
    const url = new URL(window.location.href);
    if (url.protocol === "file:")
      url.hash = params.toString();
    else {
      url.search = params.toString();
      url.hash = "";
    }
    if (url.href !== window.location.href)
      history.pushState(null, "", url);
  }
  render();
}
function credits(entry, label) {
  const row = el("div", "byline");
  if (entry.author)
    row.append(link(entry.author, entry.author_url));
  if (entry.date) {
    const date = el("time", null, entry.date.slice(0, 10));
    date.dateTime = entry.date;
    row.append(date);
  }
  if (entry.source_url)
    row.append(link(label + " ↗", entry.source_url));
  const license = entry.license?.match(/^CC BY-SA ([0-9.]+)$/);
  if (license)
    row.append(link(
        entry.license, "https://creativecommons.org/licenses/by-sa/" + license[1] + "/",
        "creativecommons.org"));
  return row;
}
function answerBox(hit) {
  const {thread, evidence} = hit;
  const answer =
      evidence ? thread.answers.find(x => x.answer_id === evidence.answer_id) : thread.answer;
  if (!answer)
    return null;
  const box = el("div", evidence ? "reply evidence" : "reply");
  const title = evidence ? "Matched answer passage" :
      answer.is_accepted ? "Accepted community answer" :
                           "Community answer";
  box.append(
      el("strong", null, title), el("p", null, evidence ? evidence.excerpt : answer.excerpt),
      credits(answer, "Original answer"));
  if (evidence) {
    const other = answer.answer_id !== thread.answer?.answer_id;
    const info =
        el("div", "evidence-note",
           other ? "Retrieved from a different reply than the archive’s default answer." :
                   "Retrieved from the archive’s default answer.");
    box.append(info);
    if (evidence.excerpt !== answer.excerpt) {
      const full = el("details");
      full.append(el("summary", null, "Read the archived reply"), el("p", null, answer.excerpt));
      box.append(full);
    }
  }
  return box;
}
function makeCard(hit, rank) {
  const t = hit.thread, card = el("article", "card"), top = el("div", "meta-row");
  top.append(el("span", "rank", "Rank " + rank));
  for (const tag of t.tags) top.append(el("span", "tag", tag));
  const h = el("h3");
  h.append(link(t.title, t.source_url));
  card.append(top, h, el("p", "question", t.question_excerpt), credits(t, "Original question"));
  const box = answerBox(hit);
  if (box)
    card.append(box);
  const answerId = hit.evidence?.answer_id ?? t.answer?.answer_id;
  const remaining = (t.answers || []).filter(a => a.answer_id !== answerId);
  if (remaining.length) {
    const d = el("details", "other-replies");
    d.append(el(
        "summary", null,
        "Read " + remaining.length + " more " + (remaining.length === 1 ? "reply" : "replies")));
    for (const a of remaining) {
      const reply = el("div", "reply");
      reply.append(
          el("strong", null, a.is_accepted ? "Accepted community answer" : "Community answer"),
          el("p", null, a.excerpt), credits(a, "Original answer"));
      d.append(reply);
    }
    card.append(d);
  }
  return card;
}
function compareColumn(label, items, other) {
  const col = el("section", "compare-column");
  const header = el("div", "compare-title");
  header.append(el("h3", null, label), el("span", "tiny", items.length + " results"));
  col.append(header);
  if (!items.length)
    col.append(el("p", "small card", "No matching threads."));
  for (const [i, hit] of items.entries()) {
    const row = el("div", "rank-item"), info = el("div");
    const a = link(hit.thread.title, hit.thread.source_url);
    a.className = "rank-title";
    const j = other.findIndex(x => x.thread.question_id === hit.thread.question_id);
    const text = j < 0 ? "Only in this list" :
        j === i        ? "Same rank" :
        j > i          ? "↑ " + (j - i) + " vs. other list" :
                         "↓ " + (i - j) + " vs. other list";
    info.append(a, el("span", "delta " + (j > i ? "up" : j >= 0 && j < i ? "down" : ""), text));
    const d = el("details");
    d.append(el("summary", null, hit.evidence ? "Inspect matched passage" : "Inspect thread"));
    d.append(
        el("p", "question", hit.thread.question_excerpt),
        credits(hit.thread, "Original question"));
    const box = answerBox(hit);
    if (box)
      d.append(box);
    info.append(d);
    row.append(el("span", "rank-no", String(i + 1).padStart(2, "0")), info);
    col.append(row);
  }
  return col;
}
async function json(path, signal) {
  const resp = await fetch(path, signal ? {signal} : {});
  if (!resp.ok) {
    let msg;
    try {
      msg = (await resp.json()).error;
    } catch {
    }
    throw new Error(msg || "Unable to load the requested data.");
  }
  return resp.json();
}
function search(method, q, signal) {
  return json("/api/search?" + new URLSearchParams({q, method, limit: "5"}), signal);
}
function panel(title, description) {
  const n = el("section", "bench-panel");
  n.append(el("h3", null, title));
  if (description)
    n.append(el("p", "small", description));
  return n;
}
function metricTable(source, columns) {
  const table = el("table", "method-table"), head = el("thead"), tr = el("tr"),
        body = el("tbody");
  tr.append(el("th", null, "Method"));
  for (const c of columns) tr.append(el("th", null, c.title));
  head.append(tr);
  table.append(head, body);
  for (const [m, scores] of Object.entries(source || {})) {
    const row = el("tr");
    row.append(el("td", null, methods[m] || m));
    for (const c of columns) {
      const value = scores[c.key], cell = el("td", "metric-number");
      if (c.bar && Number.isFinite(value)) {
        const bar = el("progress", "metric-bar");
        bar.max = 1;
        bar.value = Math.max(0, Math.min(1, value));
        bar.setAttribute("aria-hidden", "true");
        cell.append(bar);
      }
      cell.append(document.createTextNode(fmt(value, c.decimals ?? 3)));
      row.append(cell);
    }
    body.append(row);
  }
  return table;
}
function duplicateExplorer(study, threads) {
  const drawer = el("details", "duplicate-drawer");
  const heading = el("summary", null, "Inspect a duplicate title");
  drawer.append(heading);
  const entries = study.cases;
  const method = safeKey(study.methods, state.dupMethod, Object.keys(study.methods)[0]);
  const selected = entries.find(entry => String(entry.question_id) === state.dupId) || entries[0];
  drawer.open = Boolean(state.dupId);
  const controls = el("div", "bench-controls"), qLabel = el("label"), mLabel = el("label");
  const querySelect = el("select"), methodSelect = el("select");
  querySelect.id = "duplicate-picker";
  methodSelect.id = "duplicate-method";
  for (const entry of entries) querySelect.add(new Option(entry.title, entry.question_id));
  for (const key of Object.keys(study.methods))
    methodSelect.add(new Option(methods[key] || key, key));
  querySelect.value = String(selected.question_id);
  methodSelect.value = method;
  function choose(id, key, focusId) {
    setState({dupId: String(id), dupMethod: key});
    get(focusId)?.focus({preventScroll: true});
  }
  querySelect.addEventListener("change", () => choose(querySelect.value, method, querySelect.id));
  methodSelect.addEventListener(
      "change", () => choose(selected.question_id, methodSelect.value, methodSelect.id));
  qLabel.append(el("span", "tiny", "Original duplicate title"), querySelect);
  mLabel.append(el("span", "tiny", "Ranking method"), methodSelect);
  controls.append(qLabel, mLabel);
  drawer.append(controls);
  const rank = selected.ranks[method];
  const rankBox = el("div", "dup-rank");
  rankBox.append(
      el("span", "tiny", "First linked original"),
      el("strong", null, rank ? "#" + rank : "Unreturned"));
  const evidence = el("div", "dup-targets");
  evidence.append(el("strong", null, selected.title), credits(selected, "Original duplicate"));
  const targets = el("ul", "simple");
  for (const id of selected.targets) {
    const thread = threads[id], li = el("li");
    li.append(link(thread?.title || "Thread " + id, thread?.source_url));
    targets.append(li);
  }
  evidence.append(
      el("p", "tiny", "Platform-linked original" + (selected.targets.length === 1 ? "" : "s")),
      targets);
  const row = el("div", "dup-evidence");
  row.append(rankBox, evidence);
  drawer.append(row);
  const actions = el("div", "section-actions");
  actions.append(action(
      "Run this title live ↗", () => setState({view: "search", q: selected.title, method}),
      "solid"));
  const topHit = entries.find(e => e.ranks[method] === 1 && e !== selected) ||
      entries.find(e => e.ranks[method] === 1);
  const missed =
      entries.find(e => (!e.ranks[method] || e.ranks[method] > 10) && e !== selected) ||
      entries.find(e => !e.ranks[method] || e.ranks[method] > 10);
  for (const [entry, label] of [[topHit, "Show a top hit"], [missed, "Show a miss at 10"]]) {
    if (entry) {
      const button = action(label, () => choose(entry.question_id, method, querySelect.id));
      button.disabled = entry === selected;
      actions.append(button);
    }
  }
  drawer.append(actions);
  return drawer;
}

function renderBenchmark(data) {
  const content = get("bench-content");
  content.replaceChildren();
  const summary = el("div", "bench-overview-grid");
  const frozen = panel(
      "Thread retrieval",
      data.cases.length +
          " written queries with model-authored relevance labels. Higher scores mean better retrieval.");
  frozen.append(
      metricTable(
          data.methods,
          [
            {key: "ndcg_at_10", title: "nDCG@10", bar: true},
            {key: "precision_at_5", title: "P@5"},
            {key: "latency_ms_median", title: "ms¹", decimals: 2}
          ]),
      el("p", "small", "¹ Median warm Python search time. Browser rendering is excluded."));
  summary.append(frozen);
  if (data.accepted?.methods) {
    const ac = data.accepted;
    const live = panel(
        "Accepted-answer retrieval",
        ac.queries + " original question titles search " + ac.answers +
            " answer texts. The original asker’s accepted answer is the target.");
    live.append(
        metricTable(
            ac.methods,
            [
              {key: "hit_at_1", title: "Hit@1", bar: true}, {key: "hit_at_5", title: "Hit@5"},
              {key: "mrr_at_10", title: "MRR@10"}
            ]),
        el("p", "small",
           "A different reply may also help. Acceptance supplies one observed target per question."));
    summary.append(live);
  }
  if (data.duplicates?.methods) {
    const du = data.duplicates;
    const dup = panel(
        "Duplicate-question retrieval",
        du.queries + " real duplicate titles search " + du.candidates +
            " archive threads. The platform’s links identify " + du.targets +
            " distinct original threads.");
    dup.append(
        metricTable(
            du.methods,
            [
              {key: "hit_at_1", title: "Hit@1", bar: true}, {key: "hit_at_5", title: "Hit@5"},
              {key: "mrr_at_10", title: "MRR@10"}
            ]),
        el("p", "small",
           "A hit means the linked original appears by that rank. MRR rewards putting it earlier."));
    summary.append(dup);
    summary.classList.add("three-studies");
  }
  content.append(summary);
  const paired = data.comparisons?.semantic;
  if (paired && Array.isArray(paired.ci95)) {
    const comparison = el("p", "paired-note");
    comparison.append(
        el("strong", null, "Answer passages vs. Semantic. "),
        document.createTextNode(
            "Across the " + data.cases.length + " written queries, passages won " + paired.wins +
            ", lost " + paired.losses + ", and tied " + paired.ties +
            " on nDCG@10. The paired 95% interval for the average difference is [" +
            fmt(paired.ci95[0]) + ", " + fmt(paired.ci95[1]) + "]."));
    content.append(comparison);
  }
  if (data.duplicates?.cases?.length)
    content.append(duplicateExplorer(data.duplicates, data.threads));
  const detail = el("section", "bench-divider");
  detail.append(el("h2", null, "Inspect a test query"));
  const controls = el("div", "bench-controls"), qc = el("label"), mc = el("label"),
        sel = el("select"), ms = el("select");
  sel.id = "case-picker";
  ms.id = "benchmark-method";
  for (const c of data.cases) sel.add(new Option(c.id + " · " + c.query, c.id));
  for (const m of Object.keys(data.methods)) ms.add(new Option(methods[m] || m, m));
  const c = data.cases.find(x => x.id === state.caseId) || data.cases[0];
  const m = Object.hasOwn(c.rankings, state.method) ? state.method : Object.keys(c.rankings)[0];
  sel.value = c.id;
  ms.value = m;
  sel.addEventListener("change", () => {
    setState({caseId: sel.value});
    get("case-picker").focus({preventScroll: true});
  });
  ms.addEventListener("change", () => {
    setState({method: ms.value});
    get("benchmark-method").focus({preventScroll: true});
  });
  qc.append(el("span", "tiny", "Test query"), sel);
  mc.append(el("span", "tiny", "Ranking method"), ms);
  controls.append(qc, mc);
  detail.append(controls);
  content.append(detail);
  const panels = el("div", "bench-detail-grid"), r = panel("Recorded top ten"),
        note = panel("Relevance judgments");
  r.append(el("p", "bench-need", c.need));
  const list = el("ol", "audit-list"), ids = c.rankings[m] || [];
  for (const [i, id] of ids.entries()) {
    const row = el("li"), thread = data.threads[id], grade = Number(c.judgments[id] || 0);
    row.append(
        el("span", "rank-no", i + 1), link(thread?.title || ("Thread " + id), thread?.source_url),
        el("span",
           "grade " +
               (grade === 2     ? "direct" :
                    grade === 1 ? "partial" :
                                  ""),
           grade === 2     ? "Direct" :
               grade === 1 ? "Partial" :
                             "Unlisted"));
    list.append(row);
  }
  r.append(list);
  const scores = c.scores[m];
  for (const [key, label] of [["ndcg_at_10", "nDCG@10"], ["precision_at_5", "Precision@5"]]) {
    const row = el("div", "value-pair");
    row.append(el("strong", null, fmt(scores?.[key])), el("span", null, label));
    note.append(row);
  }
  note.append(el(
      "p", "small",
      "Direct matches earn grade 2. Partial matches earn grade 1. Unlisted threads score zero. These labels have not been independently human-reviewed."));
  const missing =
      Object.entries(c.judgments)
          .filter(([id, grade]) => Number(grade) > 0 && !ids.map(Number).includes(Number(id)));
  const missingSummary =
      el("p", "small",
         missing.length ? missing.length + " labeled " +
                 (missing.length === 1 ? "thread is" : "threads are") + " outside the top ten." :
                          "All labeled threads appear in the top ten.");
  note.append(missingSummary);
  if (missing.length) {
    const ul = el("ul", "simple");
    for (const [id, grade] of missing) {
      const li = el("li");
      const t = data.threads[id];
      li.append(
          link(t?.title || ("Thread " + id), t?.source_url),
          document.createTextNode(grade === 2 ? " · Direct" : " · Partial"));
      ul.append(li);
    }
    note.append(ul);
  }
  note.append(action(
      "Run this query live ↗", () => setState({view: "search", q: c.query, method: m}), "solid"));
  panels.append(r, note);
  content.append(panels);
}
async function render() {
  const n = ++requestNumber, s = {...state};
  if (controller)
    controller.abort();
  controller = new AbortController();
  const signal = controller.signal;
  const compare = s.view === "compare", audit = s.view === "benchmark";
  for (const b of document.querySelectorAll("nav button")) {
    if (b.dataset.view === s.view)
      b.setAttribute("aria-current", "page");
    else
      b.removeAttribute("aria-current");
  }
  const [title, em, intro] = views[s.view];
  get("page-title").replaceChildren(document.createTextNode(title), el("em", null, em));
  get("intro").textContent = intro;
  get("workspace").hidden = audit;
  get("benchmark").hidden = !audit;
  document.body.classList.toggle("has-results", Boolean(s.q) && !audit);
  document.title = title + em + " · CS50";
  if (audit) {
    get("bench-content").replaceChildren();
    get("bench-status").textContent = benchmark ? "" : "Loading recorded results…";
    try {
      if (!benchmark) {
        const b = await json("/api/benchmark", signal);
        if (n !== requestNumber)
          return;
        benchmark = b;
      }
      renderBenchmark(benchmark);
      get("bench-status").textContent = "";
    } catch (e) {
      if (n === requestNumber)
        get("bench-status").textContent = "Could not load the evaluation. " + e.message;
    }
    return;
  }
  field.value = s.q;
  get("method").value = s.method;
  get("right-method").value = s.right;
  get("right-control").hidden = !compare;
  get("versus").hidden = !compare;
  get("method-label").textContent = compare ? "Left method" : "Method";
  document.querySelector(".submit").firstChild.nodeValue = compare ? "Compare " : "Search ";
  get("examples").hidden = Boolean(s.q);
  get("results").hidden = !s.q;
  get("cards").replaceChildren();
  get("result-stat").textContent = "";
  get("status").textContent = "";
  get("result-heading").textContent = compare ? "Rank comparison" : "Search results";
  if (!s.q)
    return;
  const section = get("results"), cards = get("cards");
  get("status").textContent = "Searching…";
  section.setAttribute("aria-busy", "true");
  try {
    const [left, right] = await Promise.all(
        [search(s.method, s.q, signal), compare ? search(s.right, s.q, signal) : null]);
    if (n !== requestNumber)
      return;
    if (compare) {
      const ids = new Set(left.results.map(x => x.thread.question_id));
      const shared = right.results.filter(x => ids.has(x.thread.question_id)).length;
      get("result-stat").textContent = shared + " shared in the top five";
      cards.append(el(
          "p", "compare-help",
          "Arrows show how much higher or lower a thread ranks in this column. Open a thread to inspect its answer."));
      const grid = el("div", "compare-grid");
      grid.append(
          compareColumn(methods[s.method], left.results, right.results),
          compareColumn(methods[s.right], right.results, left.results));
      cards.append(grid);
    } else {
      const count = left.results.length;
      get("result-stat").textContent =
          methods[s.method] + " · " + count + (count === 1 ? " result" : " results");
      for (const [i, h] of left.results.entries()) cards.append(makeCard(h, i + 1));
    }
    get("status").textContent = !compare && !left.results.length ?
        "No matching threads. Try another term or switch the retrieval method." :
        "";
  } catch (e) {
    if (n === requestNumber)
      get("status").textContent = "Search could not finish. " + e.message;
  } finally {
    if (n === requestNumber)
      section.removeAttribute("aria-busy");
  }
}

methodOptions(get("method"));
methodOptions(get("right-method"));
document.querySelector(".home").addEventListener("click", e => {
  e.preventDefault();
  setState({view: "search", q: "", method: "passage"});
  field.focus();
});
document.querySelector("nav").addEventListener("click", e => {
  const b = e.target.closest("button[data-view]");
  if (!b || b.dataset.view === state.view)
    return;
  const view = b.dataset.view;
  if (view === "benchmark")
    setState({view});
  else
    setState({
      view,
      q: field.value.trim(),
      method: view === "compare" ? "bm25" : state.method,
      right: view === "compare" ? "passage" : state.right
    });
});
get("search-form").addEventListener("submit", e => {
  e.preventDefault();
  setState({q: field.value.trim()});
});
get("method").addEventListener(
    "change", e => setState({
                q: field.value.trim(),
                method: e.target.value,
                right: e.target.value === state.right ? state.method : state.right
              }));
get("right-method").addEventListener("change", e => setState({
                                                 q: field.value.trim(),
                                                 right: e.target.value,
                                                 method: e.target.value === state.method ?
                                                     state.right :
                                                     state.method
                                               }));
get("examples").addEventListener("click", e => {
  const b = e.target.closest("[data-query]");
  if (b)
    setState({q: b.dataset.query});
});
window.addEventListener("popstate", () => setState(parseLocation(), {push: false}));
json("/api/collection")
    .then(x => {
      get("collection").textContent = x.threads ?? "—";
      get("collection-answers").textContent = x.answers ?? "—";
    })
    .catch(() => {});
setState(parseLocation(), {push: false});
