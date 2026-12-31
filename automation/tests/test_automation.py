import unittest
from automation.daily_sync import (
    check_portal_health,
    compute_content_sha256,
    detect_corrigendum_signal,
    is_allowed_official_url,
)


class AutomationWorkerTests(unittest.TestCase):
    def test_official_domain_allowlist(self) -> None:
        self.assertTrue(is_allowed_official_url("https://upsc.gov.in/whats-new"))
        self.assertTrue(is_allowed_official_url("https://kpsc.kar.nic.in"))
        self.assertFalse(is_allowed_official_url("http://upsc.gov.in"))  # must be HTTPS
        self.assertFalse(is_allowed_official_url("https://random-job-blog.example.com"))

    def test_sha256_corrigendum_diff_detection(self) -> None:
        v1_text = "KPSC Assistant Engineer Notification. Last date: 2027-01-05."
        v1_sha = compute_content_sha256(v1_text)

        same = detect_corrigendum_signal(v1_sha, v1_text)
        self.assertFalse(same["content_changed"])
        self.assertFalse(same["requires_corrigendum_review"])

        v2_text = "KPSC Assistant Engineer Corrigendum I: Last date extended to 2027-01-12."
        changed = detect_corrigendum_signal(v1_sha, v2_text)
        self.assertTrue(changed["content_changed"])
        self.assertTrue(changed["corrigendum_mentioned"])
        self.assertTrue(changed["requires_corrigendum_review"])

    def test_portal_health_check_with_mock_fetcher(self) -> None:
        sources = [
            {
                "slug": "kpsc",
                "feed_url": "https://kpsc.kar.nic.in",
                "last_sha256": compute_content_sha256("Original Notice"),
            },
            {
                "slug": "spoof",
                "feed_url": "https://fake-jobs.example.com",
            },
        ]

        def fake_fetch(url: str) -> tuple[int, str]:
            return 200, "Official Corrigendum: Date extended by 7 days."

        report = check_portal_health(sources, fetcher=fake_fetch)
        self.assertEqual(len(report), 2)
        self.assertTrue(report[0]["healthy"])
        self.assertTrue(report[0]["requires_corrigendum_review"])
        self.assertEqual(report[1]["status"], "BLOCKED_UNVERIFIED_DOMAIN")


if __name__ == "__main__":
    unittest.main()
