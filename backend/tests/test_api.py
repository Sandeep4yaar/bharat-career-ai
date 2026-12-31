import unittest
from datetime import date, timedelta
from fastapi.testclient import TestClient

from app.config import INGESTION_API_KEY
from app.main import create_app


class BharatCareerAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app(database_url="sqlite:///:memory:", seed=True)
        self.client = TestClient(self.app)
        self.auth_headers = {"X-API-Key": INGESTION_API_KEY}

    def test_health_and_free_public_search(self) -> None:
        res = self.client.get("/api/v1/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertGreaterEqual(body["verified_vacancies"], 6)

        # Free public AI intent search: Karnataka govt
        search = self.client.get("/api/v1/vacancies", params={"q": "Karnataka govt engineering"})
        self.assertEqual(search.status_code, 200)
        data = search.json()
        self.assertEqual(data["parsed_intent"]["detected_state"], "Karnataka")
        self.assertEqual(data["parsed_intent"]["detected_sector"], "Government")
        self.assertTrue(all(v["sector"] == "Government" for v in data["items"]))
        self.assertTrue(any(v["slug"] == "kpsc-ae-civil-mech-2026" for v in data["items"]))

    def test_strict_sector_isolation_smart_alerts(self) -> None:
        # Visitor wants Karnataka Government jobs ONLY — must receive ZERO private jobs (e.g. TCS Bengaluru)
        preview = self.client.post("/api/v1/alerts/preview", json={
            "target_state": "Karnataka",
            "qualification": "ALL",
            "allowed_sectors": ["Government"],
            "cadence": "Instant + Corrigenda",
            "corrigendum_priority": True,
        })
        self.assertEqual(preview.status_code, 200)
        body = preview.json()
        self.assertTrue(body["strict_private_excluded"])
        self.assertGreater(body["match_count"], 0)
        self.assertTrue(all(m["sector"] == "Government" for m in body["matches"]))
        self.assertFalse(any(m["sector"] == "Private" for m in body["matches"]))

        # Save & retrieve rule
        created = self.client.post("/api/v1/alerts/rules", json={
            "target_state": "Karnataka",
            "qualification": "B.Tech / B.E.",
            "allowed_sectors": ["Government"],
            "corrigendum_priority": True,
        })
        self.assertEqual(created.status_code, 201)
        rule_id = created.json()["id"]

        listed = self.client.get("/api/v1/alerts/rules")
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(any(r["id"] == rule_id for r in listed.json()))

    def test_official_source_domain_verification_and_corrigendum_versioning(self) -> None:
        today = date.today()
        # Reject mismatched domain
        bad = self.client.post("/api/v1/vacancies", headers=self.auth_headers, json={
            "slug": "spoofed-job-2027",
            "title": "Fake Recruitment Listing",
            "organization": "Spoof Org",
            "sector": "Government",
            "sub_sector": "State Govt",
            "state": "Karnataka",
            "qualification": "Any Graduate",
            "industry": "Civil Services & Admin",
            "vacancies_count": 10,
            "salary_range": "₹40,000",
            "published_date": today.isoformat(),
            "closing_date": (today + timedelta(days=10)).isoformat(),
            "summary": "Should be rejected because domain does not match notification_url.",
            "official_portal_name": "KPSC",
            "official_portal_domain": "kpsc.kar.nic.in",
            "notification_ref": "FAKE/01",
            "notification_url": "https://unverified-third-party-blog.example.com/notice",
            "apply_url": "https://kpsc.kar.nic.in",
        })
        self.assertEqual(bad.status_code, 422)

        # Register a Karnataka Government alert rule first to verify corrigendum fan-out detection
        self.client.post("/api/v1/alerts/rules", json={
            "target_state": "Karnataka",
            "qualification": "B.Tech / B.E.",
            "allowed_sectors": ["Government"],
            "corrigendum_priority": True,
        })

        # Add a second corrigendum (v1.2) to KPSC vacancy and verify atomic version & deadline bump
        new_deadline = (today + timedelta(days=20)).isoformat()
        corr = self.client.post(
            "/api/v1/vacancies/kpsc-ae-civil-mech-2026/corrigenda",
            headers=self.auth_headers,
            json={
                "change_type": "Deadline Extended",
                "issued_date": today.isoformat(),
                "previous_value": "Previous extended deadline",
                "revised_value": f"Final deadline: {new_deadline}",
                "summary": "Second extension issued for technical document upload.",
                "source_ref": "KPSC/CORR/2026-210",
                "source_url": "https://kpsc.kar.nic.in",
                "revised_closing_date": new_deadline,
                "revised_vacancies_count": 430,
            },
        )
        self.assertEqual(corr.status_code, 201)
        cbody = corr.json()
        self.assertEqual(cbody["vacancy_current_version"], 3)
        self.assertEqual(cbody["updated_closing_date"], new_deadline)
        self.assertEqual(cbody["updated_vacancies_count"], 430)
        self.assertGreaterEqual(cbody["impacted_alert_rules_count"], 1)

    def test_employment_news_recommendations_and_analytics(self) -> None:
        news = self.client.get("/api/v1/employment-news")
        self.assertEqual(news.status_code, 200)
        self.assertGreaterEqual(len(news.json()), 2)

        recs = self.client.post("/api/v1/recommendations", json={
            "preferred_state": "Karnataka",
            "qualification": "B.Tech / B.E.",
            "preferred_sector": "Government",
            "limit": 3,
        })
        self.assertEqual(recs.status_code, 200)
        self.assertEqual(recs.json()[0]["vacancy"]["slug"], "kpsc-ae-civil-mech-2026")

        stats = self.client.get("/api/v1/analytics/summary")
        self.assertEqual(stats.status_code, 200)
        self.assertIn("Government", stats.json()["by_sector"])


if __name__ == "__main__":
    unittest.main()
