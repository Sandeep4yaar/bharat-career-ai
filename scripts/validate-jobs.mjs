// Usage: node scripts/validate-jobs.mjs   (exits 1 if data/jobs.json must not be published)
import { readFileSync } from "node:fs";

const { updatedAt, jobs } = JSON.parse(readFileSync(new URL("../data/jobs.json", import.meta.url), "utf8"));
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const SECTORS = ["Government", "PSU", "Private", "Apprenticeship", "Internship", "Research", "International"];
const QUALS = ["10th / 12th Pass", "Diploma / ITI", "Any Graduate", "B.Tech / B.E.", "Postgraduate / M.Tech", "PhD / Research", "Professional degree", "See official notice"];
const errors = [];
const ids = new Set();
const isDate = d => /^\d{4}-\d{2}-\d{2}$/.test(d) && !Number.isNaN(Date.parse(d));

function hostOf(url) {
  try { return new URL(url).hostname; } catch { return ""; }
}

if (updatedAt !== today) errors.push(`updatedAt is ${updatedAt}, expected ${today}`);
if (!Array.isArray(jobs) || jobs.length < 3) errors.push("fewer than 3 notices: something probably went wrong");

for (const j of jobs || []) {
  const bad = m => errors.push(`${j.id || "(no id)"}: ${m}`);
  if (!/^[a-z0-9-]+$/.test(j.id || "") || ids.has(j.id)) bad("id missing, malformed or repeated");
  ids.add(j.id);
  for (const k of ["title", "organization", "summary", "subSector", "state", "industry", "officialPortalName", "officialPortalDomain", "notificationRef"]) {
    if (!j[k]) bad(`${k} is empty`);
  }
  if (!SECTORS.includes(j.sector)) bad(`unknown sector ${j.sector}`);
  if (!QUALS.includes(j.qualification)) bad(`unknown qualification ${j.qualification}`);
  for (const k of ["publishedDate", "openingDate", "closingDate"]) {
    if (j[k] != null && !isDate(j[k])) bad(`${k} is not YYYY-MM-DD`);
  }
  if (!j.closingDate && !(j.openingDate >= today)) bad("no closing date, and not an upcoming notice");
  if (j.closingDate && j.closingDate < today) bad("already closed");
  if (j.closingDate && j.openingDate && j.openingDate > j.closingDate) bad("opens after it closes");
  if (j.vacanciesCount != null && !(Number.isInteger(j.vacanciesCount) && j.vacanciesCount > 0)) bad("vacanciesCount must be a whole number or null");
  if (!isDate(j.lastVerified || "") || j.lastVerified > today) bad("lastVerified is not a valid past date");
  for (const k of ["notificationUrl", "applyUrl"]) {
    if (!/^https:\/\//.test(j[k] || "")) bad(`${k} must be https`);
  }
  const host = hostOf(j.notificationUrl);
  if (host !== j.officialPortalDomain && !host.endsWith("." + j.officialPortalDomain)) bad(`notice is on ${host}, not on ${j.officialPortalDomain}`);
  if (j.sector === "Government" && !/\.(gov|nic|bank|ac|res)\.in$/.test(host)) bad(`${host} is not a government address`);
  if (!j.i18n?.hi?.title || !j.i18n?.hi?.summary) bad("Hindi title or summary missing");
  if (!Array.isArray(j.corrigenda) || !Array.isArray(j.tags)) bad("corrigenda and tags must be lists");
}

if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log(`OK: ${jobs.length} notices, updated ${updatedAt}`);
