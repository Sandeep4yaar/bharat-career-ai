from typing import Any

STATE_MAP = {
    "karnataka": "Karnataka", "bengaluru": "Karnataka", "bangalore": "Karnataka",
    "maharashtra": "Maharashtra", "pune": "Maharashtra", "mumbai": "Maharashtra",
    "delhi": "Delhi NCR", "ncr": "Delhi NCR",
    "tamil nadu": "Tamil Nadu", "chennai": "Tamil Nadu",
    "telangana": "Telangana", "hyderabad": "Telangana",
    "uttar pradesh": "Uttar Pradesh", "uppsc": "Uttar Pradesh",
    "gujarat": "Gujarat",
    "international": "International", "abroad": "International", "global": "International", "cern": "International",
}

SECTOR_MAP = {
    "govt": "Government", "government": "Government", "sarkari": "Government",
    "upsc": "Government", "ssc": "Government", "kpsc": "Government", "rrb": "Government", "ibps": "Government",
    "psu": "PSU", "ongc": "PSU", "ntpc": "PSU", "gate": "PSU",
    "private": "Private", "tcs": "Private", "infosys": "Private", "google": "Private",
    "apprentice": "Apprenticeship", "apprenticeship": "Apprenticeship", "nats": "Apprenticeship",
    "intern": "Internship", "internship": "Internship",
    "research": "Research", "phd": "Research", "iisc": "Research",
    "international": "International", "global": "International", "abroad": "International",
}

STOP_WORDS = {"jobs", "job", "vacancies", "vacancy", "in", "for", "and", "of", "the", "with", "near"}


def parse_ai_intent(raw_query: str) -> dict[str, Any]:
    q = (raw_query or "").strip().lower()
    parsed: dict[str, Any] = {
        "raw_query": raw_query or "",
        "detected_state": None,
        "detected_sector": None,
        "detected_qualification": None,
        "wants_corrigendum": False,
        "wants_closing_soon": False,
        "keywords": [],
    }
    if not q:
        return parsed

    for token, state_val in STATE_MAP.items():
        if token in q:
            parsed["detected_state"] = state_val
            break

    for token, sector_val in SECTOR_MAP.items():
        if token in q:
            parsed["detected_sector"] = sector_val
            break

    if "b.tech" in q or "btech" in q or "engineering" in q:
        parsed["detected_qualification"] = "B.Tech / B.E."
    elif "m.tech" in q or "mtech" in q or "postgraduate" in q:
        parsed["detected_qualification"] = "Postgraduate / M.Tech"
    elif "diploma" in q or "iti" in q:
        parsed["detected_qualification"] = "Diploma / ITI"
    elif "phd" in q:
        parsed["detected_qualification"] = "PhD / Research"
    elif "10th" in q or "12th" in q:
        parsed["detected_qualification"] = "10th / 12th Pass"

    if any(k in q for k in ("corrigendum", "corrigenda", "amended", "extended")):
        parsed["wants_corrigendum"] = True
    if any(k in q for k in ("closing soon", "urgent", "deadline")):
        parsed["wants_closing_soon"] = True

    parsed["keywords"] = [w for w in q.split() if len(w) > 1 and w not in STOP_WORDS]
    return parsed
