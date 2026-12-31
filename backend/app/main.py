from collections import Counter
from typing import Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS, DATABASE_URL, INGESTION_API_KEY
from app.database import Repository
from app.schemas import (
    CorrigendumCreate,
    EmploymentNewsOut,
    RecommendationItem,
    RecommendationRequest,
    SmartAlertPreviewResponse,
    SmartAlertRuleCreate,
    SmartAlertRuleOut,
    VacancyCreate,
    VacancyListResponse,
    VacancyOut,
)
from app.seed import seed_initial_data
from app.services.intent_parser import parse_ai_intent


def create_app(database_url: str = DATABASE_URL, seed: bool = True) -> FastAPI:
    repo = Repository(database_url=database_url)
    if seed:
        seed_initial_data(repo)

    app = FastAPI(
        title="BHARAT CAREER AI — Phase 2 API",
        description="Verified Indian Job Discovery, Corrigendum Version Diffs, and Strict Sector-Isolated Smart Alerts.",
        version="2.0.0",
    )
    app.state.repo = repo

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def require_ingestion_key(x_api_key: Optional[str] = Header(default=None)) -> None:
        if x_api_key != INGESTION_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid X-API-Key header required for verified ingestion endpoints.",
            )

    def _matches_alert_rule(vacancy: dict, target_state: str, qualification: str, allowed_sectors: list[str]) -> bool:
        if vacancy["sector"] not in allowed_sectors:
            return False
        if target_state == "All India":
            if vacancy["state"] != "All India":
                return False
        elif vacancy["state"] not in (target_state, "All India"):
            return False
        if qualification != "ALL" and vacancy["qualification"] != qualification:
            return False
        return True

    @app.get("/api/v1/health")
    def health_check():
        vacancies = repo.list_vacancies()
        return {
            "status": "ok",
            "service": "bharat-career-ai-api",
            "phase": 2,
            "database_backend": "postgresql" if repo.is_postgres else "sqlite",
            "verified_vacancies": len(vacancies),
            "active_corrigenda": sum(len(v["corrigenda"]) for v in vacancies),
        }

    # FREE PUBLIC ACCESS: Zero auth required for search, discovery, and verification reads
    @app.get("/api/v1/vacancies", response_model=VacancyListResponse)
    def list_vacancies(
        q: Optional[str] = Query(default=None, description="Natural-language AI search query"),
        sector: Optional[str] = Query(default=None),
        state: Optional[str] = Query(default=None),
        qualification: Optional[str] = Query(default=None),
        industry: Optional[str] = Query(default=None),
        corrigendum_only: bool = Query(default=False),
        closing_within_days: Optional[int] = Query(default=None, ge=1, le=365),
        sort: str = Query(default="relevance", pattern="^(relevance|closing|newest|vacancies)$"),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        intent = parse_ai_intent(q or "")
        items = repo.list_vacancies()

        filtered = []
        for v in items:
            if sector and sector != "ALL" and v["sector"] != sector:
                continue
            if state and state != "ALL":
                if state == "All India":
                    if v["state"] != "All India":
                        continue
                elif v["state"] not in (state, "All India"):
                    continue
            if qualification and qualification != "ALL" and v["qualification"] != qualification:
                continue
            if industry and industry != "ALL" and v["industry"] != industry:
                continue
            if (corrigendum_only or intent["wants_corrigendum"]) and not v["corrigenda"]:
                continue
            if closing_within_days is not None and v["days_left"] > closing_within_days:
                continue
            if intent["wants_closing_soon"] and v["days_left"] > 10:
                continue

            if q and q.strip():
                if intent["detected_state"] and v["state"] not in (intent["detected_state"], "All India"):
                    continue
                if intent["detected_sector"] and v["sector"] != intent["detected_sector"]:
                    continue
                hay = " ".join([
                    v["title"], v["organization"], v["sector"], v["sub_sector"],
                    v["state"], v["qualification"], v["industry"], v["summary"], " ".join(v["tags"])
                ]).lower()
                meaningful = [w for w in intent["keywords"] if w not in {"corrigendum", "corrigenda", "closing", "soon", "urgent"}]
                if meaningful and not any(w in hay for w in meaningful):
                    continue
            filtered.append(v)

        if sort == "closing":
            filtered.sort(key=lambda x: x["days_left"])
        elif sort == "newest":
            filtered.sort(key=lambda x: x["published_date"], reverse=True)
        elif sort == "vacancies":
            filtered.sort(key=lambda x: x["vacancies_count"], reverse=True)
        else:
            filtered.sort(key=lambda x: (not x["trending"], x["days_left"]))

        return {
            "total": len(filtered),
            "parsed_intent": intent,
            "items": filtered[offset : offset + limit],
        }

    @app.get("/api/v1/vacancies/{slug_or_id}", response_model=VacancyOut)
    def get_vacancy(slug_or_id: str):
        vacancy = repo.get_vacancy(slug_or_id)
        if not vacancy:
            raise HTTPException(status_code=404, detail="Verified vacancy not found.")
        return vacancy

    @app.post(
        "/api/v1/vacancies",
        response_model=VacancyOut,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_ingestion_key)],
    )
    def publish_verified_vacancy(payload: VacancyCreate):
        notif_host = urlparse(payload.notification_url).netloc.lower().removeprefix("www.")
        if payload.official_portal_domain not in notif_host:
            raise HTTPException(
                status_code=422,
                detail=f"notification_url host ({notif_host}) does not match declared official_portal_domain ({payload.official_portal_domain}).",
            )
        if repo.get_vacancy(payload.slug):
            raise HTTPException(status_code=409, detail="Vacancy with this slug already exists.")
        return repo.create_vacancy(payload.model_dump())

    @app.post(
        "/api/v1/vacancies/{slug_or_id}/corrigenda",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_ingestion_key)],
    )
    def publish_corrigendum(slug_or_id: str, payload: CorrigendumCreate):
        try:
            corrigendum, updated_vacancy = repo.add_corrigendum(slug_or_id, payload.model_dump())
        except KeyError:
            raise HTTPException(status_code=404, detail="Target vacancy not found.")

        impacted_rules = [
            r["id"]
            for r in repo.list_alert_rules()
            if r["corrigendum_priority"]
            and _matches_alert_rule(updated_vacancy, r["target_state"], r["qualification"], r["allowed_sectors"])
        ]
        return {
            "corrigendum": corrigendum,
            "vacancy_current_version": updated_vacancy["current_version"],
            "updated_closing_date": updated_vacancy["closing_date"],
            "updated_vacancies_count": updated_vacancy["vacancies_count"],
            "impacted_alert_rules_count": len(impacted_rules),
            "impacted_alert_rule_ids": impacted_rules,
        }

    @app.get("/api/v1/corrigenda")
    def list_corrigenda():
        items = repo.list_corrigenda()
        return {"total": len(items), "items": items}

    @app.get("/api/v1/employment-news", response_model=list[EmploymentNewsOut])
    def list_employment_news():
        return repo.list_employment_news()

    @app.get("/api/v1/analytics/summary")
    def analytics_summary():
        vacancies = repo.list_vacancies()
        return {
            "total_verified_drives": len(vacancies),
            "total_open_posts": sum(v["vacancies_count"] for v in vacancies),
            "drives_with_corrigenda": sum(1 for v in vacancies if v["corrigenda"]),
            "by_sector": dict(Counter(v["sector"] for v in vacancies)),
            "by_state": dict(Counter(v["state"] for v in vacancies)),
            "by_qualification": dict(Counter(v["qualification"] for v in vacancies)),
            "by_industry": dict(Counter(v["industry"] for v in vacancies)),
        }

    @app.post("/api/v1/recommendations", response_model=list[RecommendationItem])
    def recommend_vacancies(payload: RecommendationRequest):
        scored = []
        for v in repo.list_vacancies():
            score = 52
            reasons = []
            if v["state"] == payload.preferred_state:
                score += 22
                reasons.append(f"Matches preferred state ({payload.preferred_state})")
            elif v["state"] == "All India":
                score += 14
                reasons.append("Open to All India applicants")
            if v["qualification"] == payload.qualification:
                score += 16
                reasons.append(f"Matches qualification ({payload.qualification})")
            if v["sector"] == payload.preferred_sector:
                score += 10
                reasons.append(f"Matches preferred sector ({payload.preferred_sector})")
            scored.append({
                "match_score": min(99, score),
                "match_reasons": reasons or ["Verified active opportunity"],
                "vacancy": v,
            })
        scored.sort(key=lambda x: x["match_score"], reverse=True)
        return scored[: payload.limit]

    @app.post("/api/v1/alerts/preview", response_model=SmartAlertPreviewResponse)
    def preview_smart_alert(payload: SmartAlertRuleCreate):
        matches = [
            v for v in repo.list_vacancies()
            if _matches_alert_rule(v, payload.target_state, payload.qualification, payload.allowed_sectors)
        ]
        private_excluded = "Private" not in payload.allowed_sectors
        summary = (
            f"Strict sector isolation active: 0 Private-sector alerts will be sent. "
            f"Matched {len(matches)} verified listing(s) for {payload.target_state} ({', '.join(payload.allowed_sectors)})."
            if private_excluded
            else f"Multi-sector rule active: matched {len(matches)} verified listing(s) for {payload.target_state}."
        )
        return {
            "match_count": len(matches),
            "strict_private_excluded": private_excluded,
            "isolation_summary": summary,
            "matches": matches,
        }

    @app.post("/api/v1/alerts/rules", response_model=SmartAlertRuleOut, status_code=status.HTTP_201_CREATED)
    def create_smart_alert_rule(payload: SmartAlertRuleCreate):
        return repo.create_alert_rule(payload.model_dump())

    @app.get("/api/v1/alerts/rules", response_model=list[SmartAlertRuleOut])
    def list_smart_alert_rules():
        return repo.list_alert_rules()

    @app.delete("/api/v1/alerts/rules/{rule_id}")
    def delete_smart_alert_rule(rule_id: str):
        if not repo.delete_alert_rule(rule_id):
            raise HTTPException(status_code=404, detail="Alert rule not found.")
        return {"deleted": True, "rule_id": rule_id}

    return app


app = create_app()
