// Interface translations. The page is written in English; visible text is swapped in place.
// Dictionaries live in i18n/<lang>.json (English text -> translation).
const I18N = (() => {
  const LANGS = { en: "English", hi: "हिन्दी", bn: "বাংলা", te: "తెలుగు", mr: "मराठी", ta: "தமிழ்", gu: "ગુજરાતી", kn: "ಕನ್ನಡ", ml: "മലയാളം", pa: "ਪੰਜਾਬੀ", or: "ଓଡ଼ିଆ" };
  const ATTRS = ["placeholder", "title", "aria-label"];
  const originals = new WeakMap();
  const api = { lang: "en", LANGS, t, toEnglish, init, set };
  let dict = {};

  function t(text) {
    if (api.lang === "en" || !text) return text;
    const s = text.trim().replace(/\s+/g, " ");
    if (dict[s]) return dict[s];
    let m;
    // Compound text is translated piece by piece: "A • B", "Label: value", "Name (detail)"
    if (s.includes(" • ")) return s.split(" • ").map(t).join(" • ");
    if ((m = s.match(/^(.+?)( •|:| \()$/)) && dict[m[1]]) return dict[m[1]] + m[2];
    if ((m = s.match(/^([^:]+): (.+)$/)) && dict[m[1]]) return `${dict[m[1]]}: ${t(m[2])}`;
    if ((m = s.match(/^(.+?) \((.+)\)$/)) && (dict[m[1]] || /^\d/.test(m[1]))) return `${t(m[1])} (${t(m[2])})`;
    return text;
  }

  // Lets people search with translated names, e.g. "कर्नाटक" -> "Karnataka"
  function toEnglish(query) {
    if (api.lang === "en") return query;
    const q = query.trim();
    const hits = Object.entries(dict).filter(([en, tr]) => en.length < 30 && tr.length > 2 && q.includes(tr)).sort((a, b) => b[1].length - a[1].length);
    return hits.reduce((out, [en, tr]) => out.split(tr).join(en), q);
  }

  function skip(el) { return !el || el.closest("script,style,[data-no-i18n]"); }

  function textNode(n) {
    if (!originals.has(n)) { if (!/[A-Za-z]/.test(n.nodeValue) || skip(n.parentElement)) return; originals.set(n, n.nodeValue); }
    const en = originals.get(n), out = t(en);
    const next = out === en ? en : en.match(/^\s*/)[0] + out + en.match(/\s*$/)[0];
    if (n.nodeValue !== next) n.nodeValue = next;
  }

  function attrs(el) {
    if (skip(el)) return;
    ATTRS.forEach(a => {
      if (!el.hasAttribute(a)) return;
      const store = "i18n" + a.replace("-", "");
      if (el.dataset[store] === undefined) el.dataset[store] = el.getAttribute(a);
      el.setAttribute(a, t(el.dataset[store]));
    });
  }

  function apply(root) {
    if (root.nodeType === 3) return textNode(root);
    if (root.nodeType !== 1) return;
    attrs(root);
    root.querySelectorAll("[placeholder],[title],[aria-label]").forEach(attrs);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) textNode(w.currentNode);
  }

  async function set(lang) {
    if (!LANGS[lang]) lang = "en";
    let next = {};
    if (lang !== "en") {
      try {
        const res = await fetch(`./i18n/${lang}.json`);
        if (!res.ok) throw new Error("HTTP " + res.status);
        next = await res.json();
      } catch (e) { showToast("Could not load this language. Please try again."); lang = "en"; }
    }
    dict = next;
    api.lang = lang;
    document.documentElement.lang = lang;
    document.getElementById("lang-select").value = lang;
    safeSaveStorage("bcai_lang", lang);
    apply(document.body);
    if (RAW_JOBS.length) refreshJobs();
  }

  function init() {
    const sel = document.getElementById("lang-select");
    sel.innerHTML = Object.entries(LANGS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
    sel.addEventListener("change", () => set(sel.value));
    new MutationObserver(list => { if (api.lang !== "en") list.forEach(m => m.addedNodes.forEach(apply)); })
      .observe(document.body, { childList: true, subtree: true });
    // First visit: a shared ?lang= link, then the saved choice, then the browser's language
    const wanted = new URLSearchParams(location.search).get("lang") || safeLoadStorage("bcai_lang", null)
      || (navigator.languages || []).map(l => l.split("-")[0]).find(l => LANGS[l]) || "en";
    if (wanted !== "en") set(wanted);
  }
  return api;
})();
