"""
Unit tests for Flask API endpoints.
"""

import json
import unittest
from web.app import app


class TestAPI(unittest.TestCase):

    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    def test_index_page(self):
        resp = self.app.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Turnitout", resp.data)

    def test_presets_api(self):
        resp = self.app.get("/api/presets")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("academic", data)
        self.assertIn("essay", data)

    def test_detect_api(self):
        payload = {"text": "In today's fast-paced world, artificial intelligence plays a crucial role."}
        resp = self.app.post("/api/detect", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("ai_probability", data)
        self.assertIn("verdict", data)

    def test_humanize_api(self):
        payload = {
            "text": "Furthermore, it is important to remember that education plays a pivotal role in society.",
            "tone": "standard",
            "intensity": 0.50
        }
        resp = self.app.post("/api/humanize", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("humanized_text", data)
        self.assertIn("metrics", data)
        self.assertGreater(data["metrics"]["uniqueness_score"], 60.0)

    def test_model_status_api(self):
        resp = self.app.get("/api/model/status")
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIn("model_version", data)

    def test_seo_and_ads_endpoints(self):
        idx = self.app.get("/")
        self.assertEqual(idx.status_code, 200)
        self.assertIn(b"application/ld+json", idx.data)
        self.assertIn(b"https://turnitout-ai.vercel.app/", idx.data)

        for route in [
            "/turnitin-ai-humanizer",
            "/docx-format-preserving-humanizer",
            "/latex-academic-humanizer",
            "/plagiarism-remover",
            "/about",
            "/contact",
            "/compare/quillbot-alternative",
            "/compare/stealthgpt-alternative",
            "/llms.txt",
            "/privacy",
            "/terms",
        ]:
            r = self.app.get(route)
            self.assertEqual(r.status_code, 200, f"Failed route {route}")

        sm = self.app.get("/sitemap.xml")
        self.assertEqual(sm.status_code, 200)
        self.assertIn(b"/turnitin-ai-humanizer", sm.data)
        self.assertIn(b"/plagiarism-remover", sm.data)

        rb = self.app.get("/robots.txt")
        self.assertEqual(rb.status_code, 200)
        self.assertIn(b"Sitemap:", rb.data)

        ads = self.app.get("/ads.txt")
        self.assertEqual(ads.status_code, 200)
        self.assertIn(b"google.com", ads.data)

        fav = self.app.get("/favicon.svg")
        self.assertEqual(fav.status_code, 200)
        og = self.app.get("/og-image.svg")
        self.assertEqual(og.status_code, 200)
        self.assertIn(b"TURNITOUT STUDIO", og.data)
        self.assertIn(b"og-image.svg", idx.data)
        mf = self.app.get("/site.webmanifest")
        self.assertEqual(mf.status_code, 200)

    def test_inr_pricing_upi_and_github_gate(self):
        # 1. First document -> Rs 10
        q1 = self.app.post("/api/pricing/quote", json={"word_count": 600, "doc_index": 1})
        self.assertEqual(q1.status_code, 200)
        self.assertEqual(json.loads(q1.data)["amount_inr"], 10)

        # 2. Second+ standard document -> Rs 20
        q2 = self.app.post("/api/pricing/quote", json={"word_count": 600, "doc_index": 2})
        self.assertEqual(q2.status_code, 200)
        self.assertEqual(json.loads(q2.data)["amount_inr"], 20)

        # 3. Huge document -> Rs 30
        q3 = self.app.post("/api/pricing/quote", json={"word_count": 3200, "doc_index": 1})
        self.assertEqual(q3.status_code, 200)
        self.assertEqual(json.loads(q3.data)["amount_inr"], 30)

        # 4. UPI QR image & GitHub gate markup
        qr = self.app.get("/static/img/upi-qr.jpg")
        self.assertEqual(qr.status_code, 200)
        qr.close()
        idx = self.app.get("/")
        self.assertIn(b"ramnivas.nani@okaxis", idx.data)
        self.assertIn(b"modal-github-gate", idx.data)
        self.assertIn(b"ramnivasattanti2008-cloud/turnitout", idx.data)

        # 5. GitHub username validation & IndexNow key
        bad = self.app.post("/api/github/verify", json={"username": "invalid user!"})
        self.assertEqual(bad.status_code, 400)
        idxnow = self.app.get("/turnitout-indexnow-2026.txt")
        self.assertEqual(idxnow.status_code, 200)
        self.assertIn(b"turnitout-indexnow-2026", idxnow.data)


if __name__ == "__main__":
    unittest.main()
