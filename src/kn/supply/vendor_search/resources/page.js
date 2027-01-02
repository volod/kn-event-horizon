"use strict";
const STORE = "kn.vendor-search.notes.v1";
const KEPT = new Set(["manufacturer", "service"]);
const BASES = ["typical", "minimum", "maximum", "measured", "unknown"];
const vendorOf = (id) => KN.vendors.find((vendor) => vendor.id === id);
const clean = (text) => text.trim().replace(/\s+/g, " ");
const same = (text) => clean(text).toLowerCase();

// The request decides the fit. No vendor result is read.
function analyse(request) {
  const query = clean(request.query);
  const exact = /^(?=.*[a-z])(?=.*\d)[a-z0-9][a-z0-9.\/+_-]{4,}$/i.test(query);
  const words = query.toUpperCase().split(" ");
  const owner = KN.vendors.find((vendor) =>
    vendor.families.some((family) => words.some((word) => word.startsWith(family))));
  const maker = same(request.maker);
  const named = maker && KN.vendors.find((vendor) => vendor.kind === "manufacturer" &&
    (same(vendor.name).startsWith(maker) || vendor.aliases.includes(maker)));
  const vendors = KN.vendors.map((vendor) => {
    const makes = KEPT.has(vendor.kind);
    let reason = "fits";
    if (!query) reason = "no_query";
    else if (request.class && !vendor.classes.includes(request.class)) reason = "other_class";
    else if (makes && maker && vendor !== named) reason = "other_maker";
    else if (makes && !maker && owner && vendor !== owner) reason = "other_family";
    else if (vendor.exact_part_only && !exact) reason = "needs_part";
    return { vendor, reason, text: makes || !maker ? query : query + " " + clean(request.maker) };
  });
  return { query, exact, owner, vendors };
}

function target(vendor, text) {
  return vendor.search ? vendor.search.url.replace("{query}", () => encodeURIComponent(text)) : vendor.home;
}

// Parts share a comparison only under one parameter, unit, condition and basis.
function compare(notes) {
  const groups = new Map();
  for (const note of notes) {
    const key = JSON.stringify([same(note.parameter), clean(note.unit), same(note.condition), note.basis]);
    groups.set(key, [...(groups.get(key) || []), note]);
  }
  const matched = [], open = [];
  for (const group of groups.values()) {
    const known = group[0].condition && group[0].basis !== "unknown";
    if (known && new Set(group.map((note) => same(note.part))).size > 1) matched.push(group);
    else open.push(...group.map((note) => ({ note, lack: known ? "lack_second" : "lack_condition" })));
  }
  return { matched, open };
}

const keepable = (notes) => notes.filter((note) => KEPT.has((vendorOf(note.vendor) || {}).kind));

function csv(notes) {
  const fields = ["vendor", "part", "parameter", "value", "unit", "condition", "basis", "address", "noted_at"];
  const cell = (value) => '"' + String(value).replace(/"/g, '""') + '"';
  return [fields, ...keepable(notes).map((note) => fields.map((field) => note[field]))]
    .map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

function start() {
  const at = (id) => document.getElementById(id);
  let locale = (navigator.language || "en").startsWith("uk") ? "uk" : "en";
  const t = (key) => KN.messages[locale][key];
  const fill = (key, values) => t(key).replace(/\{(\w+)\}/g, (_, name) => values[name]);
  const make = (tag, text, style) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (style) node.className = style;
    return node;
  };
  const link = (href, text) => {
    const node = make("a", text);
    node.href = href; node.target = "_blank"; node.rel = "noopener noreferrer";
    return node;
  };
  // Terms that permit the home page only also forbid a link to a terms or product page.
  const cite = (vendor, href, text) => {
    if (vendor.links === "allowed") return link(href, text);
    const node = make("span", text + ": ");
    node.append(make("code", href));
    return node;
  };
  let notes = [];
  try {
    const stored = JSON.parse(localStorage.getItem(STORE) || "[]");
    if (Array.isArray(stored)) notes = keepable(stored);
  } catch { notes = []; }

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
  }
  function options(select, values) {
    const old = select.value;
    select.replaceChildren(...values.map(([value, text]) => {
      const node = make("option", text); node.value = value; return node;
    }));
    if (values.some(([value]) => value === old)) select.value = old;
  }
  function showRequest() {
    const result = analyse({ query: at("query").value, maker: at("maker").value, class: at("class").value });
    at("analysis").textContent = !result.query ? t("no_query")
      : t(result.exact ? "is_part" : "is_keyword") + (result.owner ? " " + fill("family", { vendor: result.owner.name }) : "");
    at("vendors").replaceChildren(...result.vendors.map(({ vendor, reason, text }) => {
      const row = make("tr", undefined, reason === "fits" ? "" : "unfit");
      const name = make("td", vendor.name);
      name.append(make("div", t("kind_" + vendor.kind), "note"));
      const rule = make("td", t("rule_" + vendor.id.replace(/-/g, "_")));
      const source = make("div", undefined, "note");
      source.append(cite(vendor, vendor.terms.uri, t("terms_" + vendor.terms.basis)));
      rule.append(source);
      const action = make("td");
      const button = make("button", t(vendor.search ? "open" : "copy_open"), reason === "fits" ? "main" : "");
      button.type = "button"; button.disabled = !result.query;
      const state = make("div", vendor.search && vendor.search.address === "unconfirmed" ? t("unconfirmed") : "", "note");
      button.addEventListener("click", async () => {
        const copied = await copy(text);
        if (!vendor.search) state.textContent = fill(copied ? "copied" : "not_copied", { text });
        window.open(target(vendor, text), "_blank", "noopener,noreferrer");
      });
      action.append(button, state);
      row.append(name, make("td", t("fit_" + reason)), rule, action);
      return row;
    }));
  }
  function noteRow(note, lack) {
    const row = make("tr");
    const where = make("td");
    where.append(cite(vendorOf(note.vendor), note.address, vendorOf(note.vendor).name));
    const remove = make("button", t("remove")); remove.type = "button";
    remove.addEventListener("click", () => { notes = notes.filter((other) => other !== note); save(); });
    const last = make("td"); last.append(remove);
    row.append(make("td", note.part), make("td", note.value + " " + note.unit), where, make("td", lack ? t(lack) : ""), last);
    return row;
  }
  function table(rows) {
    const scroll = make("div", undefined, "scroll"), body = make("tbody"), node = make("table");
    body.append(...rows); node.append(body); scroll.append(node);
    return scroll;
  }
  function label(note) {
    return [note.parameter, note.unit, note.condition || t("no_condition"), t("basis_" + note.basis)].join(" | ");
  }
  function showNotes() {
    const { matched, open } = compare(notes);
    const box = at("groups");
    box.replaceChildren(...matched.map((group) => {
      const node = make("section", undefined, "group");
      node.append(make("strong", label(group[0])), table(group.map((note) => noteRow(note))));
      return node;
    }));
    if (open.length) {
      const node = make("section", undefined, "group");
      node.append(make("strong", t("not_comparable")), table(open.map(({ note, lack }) => {
        const row = noteRow(note, lack);
        row.firstChild.append(make("div", label(note), "note"));
        return row;
      })));
      box.append(node);
    }
    at("export").disabled = !keepable(notes).length;
    at("stored").textContent = fill("stored", { kept: keepable(notes).length, open: notes.length - keepable(notes).length });
  }
  function save() {
    try { localStorage.setItem(STORE, JSON.stringify(keepable(notes))); } catch { /* The notes stay open. */ }
    showNotes();
  }
  function translate() {
    document.documentElement.lang = locale;
    document.title = t("title");
    for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
    at("locale").textContent = t("other_locale");
    const classes = [...new Set(KN.vendors.flatMap((vendor) => vendor.classes))].sort();
    options(at("class"), [["", t("any_class")], ...classes.map((name) => [name, t("class_" + name)])]);
    options(at("n-vendor"), KN.vendors.map((vendor) => [vendor.id, vendor.name]));
    options(at("n-basis"), BASES.map((name) => [name, t("basis_" + name)]));
    showRequest(); showNotes();
  }
  at("locale").addEventListener("click", () => { locale = locale === "en" ? "uk" : "en"; translate(); });
  at("request").addEventListener("input", showRequest);
  at("request").addEventListener("submit", (event) => event.preventDefault());
  at("note").addEventListener("submit", (event) => {
    event.preventDefault();
    const field = (name) => clean(at("n-" + name).value);
    notes.push({ vendor: field("vendor"), part: field("part"), parameter: field("parameter"), value: Number(field("value")),
      unit: field("unit"), condition: field("condition"), basis: field("basis"), address: field("address"),
      noted_at: new Date().toISOString() });
    for (const name of ["part", "value", "address"]) at("n-" + name).value = "";
    save(); at("n-part").focus();
  });
  at("export").addEventListener("click", () => {
    const href = URL.createObjectURL(new Blob([csv(notes)], { type: "text/csv" }));
    const node = make("a"); node.href = href; node.download = "vendor-notes.csv"; node.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  });
  translate();
}
if (typeof document !== "undefined") start();
