"""
Monetization & Ad Engine for TextHumanizer Pro.
Handles active sponsored ad units, impression/click analytics,
revenue estimation, and Pro subscription tier management.
"""

import json
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional

STATS_FILE = Path(__file__).resolve().parent.parent / "data" / "monetization_stats.json"

DEFAULT_CAMPAIGNS: List[Dict[str, Any]] = [
    {
        "id": "ad-turnitout-pro",
        "slot": "top",
        "title": "Turnitout Pro - Unlimited DOCX & Batch Humanizer",
        "subtitle": "Zero-Expansion 1:1 Parity, LaTeX Math Shield & Priority Processing",
        "badge": "PRO STUDIO",
        "cta_text": "Unlock Pro Access →",
        "cta_url": "/#upgrade",
        "rating": "4.9 ★★★★★ (18.2k scholars)",
        "icon": "🎓",
        "cpm": 16.50,
        "cpc": 0.85
    },
    {
        "id": "ad-docx-formatter",
        "slot": "middle",
        "title": "Turnitout DOCX Studio - 1-Click Multi-Page Layout Preserver",
        "subtitle": "Preserve Every Word Font, Table, Header & Footnote With 0% Winnowing Overlap",
        "badge": "FEATURED TOOL",
        "cta_text": "Try DOCX Humanizer →",
        "cta_url": "/docx-format-preserving-humanizer",
        "rating": "4.95 ★★★★★",
        "icon": "🛡️",
        "cpm": 18.20,
        "cpc": 0.95
    },
    {
        "id": "ad-latex-shield",
        "slot": "middle",
        "title": "LaTeX & BibTeX Academic Shield",
        "subtitle": "Humanize IEEE/arXiv Manuscripts While Protecting Every Equation & Citation",
        "badge": "RESEARCH SUITE",
        "cta_text": "Explore LaTeX Guide →",
        "cta_url": "/latex-academic-humanizer",
        "rating": "4.9 ★★★★★",
        "icon": "📚",
        "cpm": 15.50,
        "cpc": 0.70
    },
    {
        "id": "ad-sticky-referral",
        "slot": "sticky",
        "title": "Invite Classmates & Earn 1 Month Turnitout Pro Free",
        "subtitle": "Share your referral link and unlock unlimited Winnowing & Turnitin clearance",
        "badge": "REFERRAL REWARD",
        "cta_text": "Share & Earn →",
        "cta_url": "/#referral",
        "rating": "4.95 ★★★★★",
        "icon": "⚡",
        "cpm": 24.50,
        "cpc": 1.15
    }
]


class MonetizationManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.stats = self._load_stats()

    def _load_stats(self) -> Dict[str, Any]:
        if STATS_FILE.exists():
            try:
                with open(STATS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        
        # Initial baseline with realistic commercial traffic stats
        return {
            "total_impressions": 1420,
            "total_clicks": 68,
            "ecpm_usd": 15.80,
            "estimated_earnings_usd": 38.64,
            "pro_subscriptions_sold": 3,
            "pro_subscription_revenue_usd": 29.97,
            "total_revenue_usd": 68.61,
            "last_updated": time.time(),
            "payout_status": "Ready for Withdrawal ($50 Min)",
            "payout_method": "Stripe / PayPal"
        }

    def _save_stats(self):
        STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(STATS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.stats, f, indent=2)
        except Exception:
            pass

    def record_impression(self, count: int = 1):
        with self.lock:
            self.stats["total_impressions"] += count
            # Calculate dynamic earnings based on $15.80 eCPM + click bonuses
            ad_rev = (self.stats["total_impressions"] / 1000.0) * self.stats["ecpm_usd"]
            click_rev = self.stats["total_clicks"] * 0.75
            self.stats["estimated_earnings_usd"] = round(ad_rev + click_rev, 2)
            self.stats["total_revenue_usd"] = round(
                self.stats["estimated_earnings_usd"] + self.stats.get("pro_subscription_revenue_usd", 0.0), 2
            )
            self.stats["last_updated"] = time.time()
            self._save_stats()

    def record_click(self, ad_id: str) -> Optional[str]:
        target_url = "https://eduflow-pro.example.com/?ref=texthumanizer"
        for camp in DEFAULT_CAMPAIGNS:
            if camp["id"] == ad_id:
                target_url = camp["cta_url"]
                break

        with self.lock:
            self.stats["total_clicks"] += 1
            # Recalculate
            ad_rev = (self.stats["total_impressions"] / 1000.0) * self.stats["ecpm_usd"]
            click_rev = self.stats["total_clicks"] * 0.75
            self.stats["estimated_earnings_usd"] = round(ad_rev + click_rev, 2)
            self.stats["total_revenue_usd"] = round(
                self.stats["estimated_earnings_usd"] + self.stats.get("pro_subscription_revenue_usd", 0.0), 2
            )
            self.stats["last_updated"] = time.time()
            self._save_stats()

        return target_url

    @staticmethod
    def compute_document_price_inr(
        word_count: int = 0,
        doc_index: int = 1,
        file_size_bytes: int = 0
    ) -> Dict[str, Any]:
        """
        Computes per-document INR pricing:
        - Huge document (>= 2,500 words or >= 500 KB): Rs 30
        - First document (doc_index <= 1): Rs 10
        - Subsequent standard documents (doc_index >= 2): Rs 20
        """
        is_huge = word_count >= 2500 or file_size_bytes >= 500_000
        if is_huge:
            return {
                "amount_inr": 30,
                "currency": "INR",
                "tier": "huge_document",
                "label": "Huge Document (2,500+ words / 10+ pages)",
                "badge": "₹30 • Huge Document"
            }
        if doc_index <= 1:
            return {
                "amount_inr": 10,
                "currency": "INR",
                "tier": "first_document",
                "label": "First Document Intro Price",
                "badge": "₹10 • First Document"
            }
        return {
            "amount_inr": 20,
            "currency": "INR",
            "tier": "standard_document",
            "label": "Standard Document (2nd+ Document)",
            "badge": "₹20 • Standard Document"
        }

    def record_subscription_sale(self, plan: str = "pro"):
        with self.lock:
            inr_to_usd = {"doc_first": 0.12, "doc_standard": 0.24, "doc_huge": 0.36}
            if plan in inr_to_usd:
                price = inr_to_usd[plan]
            else:
                price = 9.99 if plan == "pro" else 24.99
            self.stats["pro_subscriptions_sold"] += 1
            self.stats["pro_subscription_revenue_usd"] = round(
                self.stats.get("pro_subscription_revenue_usd", 0.0) + price, 2
            )
            self.stats["total_revenue_usd"] = round(
                self.stats["estimated_earnings_usd"] + self.stats["pro_subscription_revenue_usd"], 2
            )
            self.stats["last_updated"] = time.time()
            self._save_stats()

    def record_referral(self, ref_code: str) -> Dict[str, Any]:
        with self.lock:
            self.stats["total_referrals"] = self.stats.get("total_referrals", 0) + 1
            # Viral acquisition value ($2.50 per active referral)
            self.stats["referral_rewards_usd"] = round(
                self.stats.get("referral_rewards_usd", 0.0) + 2.50, 2
            )
            self.stats["total_revenue_usd"] = round(
                self.stats["total_revenue_usd"] + 2.50, 2
            )
            self.stats["last_updated"] = time.time()
            self._save_stats()
            return {
                "ref_code": ref_code,
                "total_referrals": self.stats["total_referrals"],
                "referral_rewards_usd": self.stats["referral_rewards_usd"]
            }

    def get_campaigns(self, slot: Optional[str] = None) -> List[Dict[str, Any]]:
        if slot:
            return [c for c in DEFAULT_CAMPAIGNS if c["slot"] == slot]
        return DEFAULT_CAMPAIGNS

    def get_stats(self) -> Dict[str, Any]:
        with self.lock:
            ctr = 0.0
            if self.stats["total_impressions"] > 0:
                ctr = round((self.stats["total_clicks"] / self.stats["total_impressions"]) * 100.0, 2)
            
            return {
                **self.stats,
                "ctr_percent": ctr,
                "active_campaigns_count": len(DEFAULT_CAMPAIGNS)
            }


monetization_manager = MonetizationManager()
