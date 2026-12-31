// Loads data/jobs.json, drops expired notices and prepares it for display.
const EMPTY_NOTE = '<p class="py-4 text-xs text-sec">No current notices in this section.</p>';

function todayIST() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}
function postsText(j) { return j.vacanciesCount ? "Posts: " + j.vacanciesCount.toLocaleString("en-IN") : "Posts: see notice"; }
function daysText(j) {
  if (j.openingDate && j.openingDate > todayIST()) return "Opens: " + j.openingDate;
  if (!j.closingDate) return "Not announced";
  return j.daysLeft === 0 ? "Closes today" : "Days left: " + j.daysLeft;
}
function closeText(j) { return j.closingDate ? "Closes: " + j.closingDate : "Closing date not announced"; }

function cleanValue(v, key) {
  if (typeof v === "string") {
    if (/Url$/.test(key || "") && !/^https:\/\//i.test(v)) return "#";
    return v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  if (Array.isArray(v)) return v.map(x => cleanValue(x, key));
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, cleanValue(x, k)]));
  return v;
}

let RAW_JOBS = [];

function refreshJobs() {
  const today = todayIST();
  JOBS_DB.length = 0;
  RAW_JOBS.filter(j => !j.closingDate || j.closingDate >= today).forEach(j => {
    const local = (j.i18n && j.i18n[I18N.lang]) || {};
    JOBS_DB.push({
      ...j,
      title: local.title || j.title,
      summary: local.summary || j.summary,
      tags: [...(j.tags || []), j.title, j.summary],
      corrigenda: j.corrigenda || [],
      // Notices without a closing date sort last
      daysLeft: j.closingDate ? Math.round((Date.parse(j.closingDate) - Date.parse(today)) / 864e5) : 9999
    });
  });
  const set = (id, n) => { document.getElementById(id).dataset.target = n; };
  set("stat-notices", JOBS_DB.length);
  set("stat-sources", new Set(JOBS_DB.map(j => j.officialPortalDomain)).size);
  set("stat-corrigenda", JOBS_DB.reduce((n, j) => n + j.corrigenda.length, 0));
  set("stat-posts", JOBS_DB.reduce((n, j) => n + (j.vacanciesCount || 0), 0));
  window.__countersReady = true;
  renderHomepageSections();
  renderExplorer();
  renderRecommendations();
  updateAlertPreview();
  updateSavedUI();
  animateCounters();
  if (window.Chart) renderAnalyticsChart();
}

async function loadJobsData() {
  try {
    const res = await fetch("./data/jobs.json", { cache: "no-cache" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    RAW_JOBS = data.jobs.map(j => cleanValue(j));
    document.getElementById("data-updated").textContent = data.updatedAt;
    refreshJobs();
  } catch (e) {
    showToast("Could not load the latest notices. Please reload the page.");
  }
}
