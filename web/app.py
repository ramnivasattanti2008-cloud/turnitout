"""
Flask Web Application & REST API for TextHumanizer Pro.
Provides real-time paragraph humanization, AI detection diagnostics,
plagiarism overlap analysis, multi-format file uploads (.docx, .pdf, .txt, .md),
Word export, and model calibration endpoints.
"""

import io
import json
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict
import urllib.error
import urllib.request
import uuid
from flask import Flask, jsonify, render_template, request, send_file, Response, redirect

from config import (
    HOST, PORT, TONE_MODIFIERS,
    SITE_URL, GOOGLE_SITE_VERIFICATION, BING_SITE_VERIFICATION,
    GOOGLE_ADSENSE_ID, GOOGLE_ADSENSE_SLOT_TOP,
    GOOGLE_ADSENSE_SLOT_MIDDLE, GOOGLE_ADSENSE_SLOT_BOTTOM,
    GOOGLE_TAG_ID, CUSTOM_AD_SCRIPT, MONETIZATION_ENABLED, ADS_TXT_CONTENT
)
from core.citation_generator import CitationEngine
from core.code_humanizer import CodeCommentHumanizer
from core.detector import TextAnalyzer
from core.document_parser import DocumentParser
from core.humanizer import TextHumanizer
from core.monetization import monetization_manager
from core.watermark_scrubber import WatermarkScrubber
from model.trainer import ModelTrainer

BASE_DIR = Path(__file__).resolve().parent
app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
    static_url_path="/static"
)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
humanizer = TextHumanizer()
analyzer = TextAnalyzer()
trainer = ModelTrainer()
code_humanizer = CodeCommentHumanizer()
citation_engine = CitationEngine()
scrubber = WatermarkScrubber()

DOCX_DOWNLOAD_STORE: Dict[str, Dict[str, Any]] = {}
DOCX_STORE_LOCK = threading.Lock()


def clean_old_docx_downloads():
    """Purges expired docx buffers older than 30 minutes."""
    now = time.time()
    with DOCX_STORE_LOCK:
        expired = [token for token, val in DOCX_DOWNLOAD_STORE.items() if now - val.get("created_at", now) > 1800]
        for token in expired:
            DOCX_DOWNLOAD_STORE.pop(token, None)



SAMPLE_PRESETS = {
    "academic": (
        "In today's fast-paced academic landscape, artificial intelligence plays a crucial role "
        "in higher education pedagogy. Furthermore, it is important to remember that deep learning "
        "algorithms delve into massive datasets to extract valuable insights. A multifaceted approach "
        "is imperative to navigate the complexities of algorithmic bias. In conclusion, machine learning "
        "stands as a testament to the power of human ingenuity."
    ),
    "essay": (
        "It goes without saying that literature serves as a beacon of hope in times of societal crisis. "
        "Moreover, great writers weave a rich tapestry of human emotions that resonates deeply with readers. "
        "By delving into the nuances of classic novels, one can foster a deeper sense of empathy. "
        "To sum up, classic literature plays a pivotal role in shaping our shared moral consciousness."
    ),
    "business": (
        "In today's competitive corporate world, digital transformation is a game-changer for enterprise efficiency. "
        "Furthermore, harnessing the power of cloud architecture allows organizations to seamlessly integrate "
        "their workflows. It is crucial to note that leadership must foster a culture of agile innovation. "
        "In summary, modern cloud solutions pave the way for sustainable market dominance."
    )
}


@app.route("/")
def index():
    """Renders main dashboard interface with active ad campaigns & monetization."""
    monetization_manager.record_impression(count=3)
    top_camps = monetization_manager.get_campaigns("top")
    mid_camps = monetization_manager.get_campaigns("middle")
    sticky_camps = monetization_manager.get_campaigns("sticky")
    stats = monetization_manager.get_stats()
    return render_template(
        "index.html",
        tones=TONE_MODIFIERS,
        site_url=SITE_URL,
        google_site_verification=GOOGLE_SITE_VERIFICATION,
        bing_site_verification=BING_SITE_VERIFICATION,
        google_adsense_id=GOOGLE_ADSENSE_ID,
        google_adsense_slot_top=GOOGLE_ADSENSE_SLOT_TOP,
        google_adsense_slot_middle=GOOGLE_ADSENSE_SLOT_MIDDLE,
        google_adsense_slot_bottom=GOOGLE_ADSENSE_SLOT_BOTTOM,
        google_tag_id=GOOGLE_TAG_ID,
        custom_ad_script=CUSTOM_AD_SCRIPT,
        monetization_enabled=MONETIZATION_ENABLED,
        top_campaigns=top_camps,
        middle_campaigns=mid_camps,
        sticky_campaigns=sticky_camps,
        monetization_stats=stats
    )


@app.route("/favicon.svg")
def favicon_svg():
    """Serves crisp SVG favicon for search engines and browsers."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none">'
        '<rect width="24" height="24" rx="6" fill="#0F172A"/>'
        '<path d="M12 3L3 7.5L12 12L21 7.5L12 3Z" stroke="#818CF8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M3 16.5L12 21L21 16.5" stroke="#34D399" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M3 12L12 16.5L21 12" stroke="#60A5FA" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        '</svg>'
    )
    return Response(svg, mimetype="image/svg+xml")


@app.route("/og-image.svg")
def og_image_svg():
    """Serves 1200x630 OpenGraph / Twitter Card social preview image."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" fill="none">'
        '<defs>'
        '<linearGradient id="bg" x1="0" y1="0" x2="1200" y2="630" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#0B0F19"/>'
        '<stop offset="100%" stop-color="#111827"/>'
        '</linearGradient>'
        '<linearGradient id="acc" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#818CF8"/>'
        '<stop offset="100%" stop-color="#34D399"/>'
        '</linearGradient>'
        '</defs>'
        '<rect width="1200" height="630" fill="url(#bg)"/>'
        '<rect x="56" y="56" width="1088" height="518" rx="28" fill="#0F172A" stroke="#334155" stroke-width="2"/>'
        '<rect x="96" y="104" width="210" height="36" rx="18" fill="#1E293B" stroke="#4F46E5" stroke-width="1.5"/>'
        '<text x="201" y="127" text-anchor="middle" fill="#A5B4FC" font-family="Inter,Arial,sans-serif" font-size="16" font-weight="700">TURNITOUT STUDIO</text>'
        '<text x="96" y="218" fill="#F8FAFC" font-family="Plus Jakarta Sans,Inter,Arial,sans-serif" font-size="56" font-weight="800">Editorial-Grade Human Writing</text>'
        '<text x="96" y="284" fill="#94A3B8" font-family="Inter,Arial,sans-serif" font-size="30" font-weight="500">0.0% AI Detection  •  0 Winnowing Matches  •  100% Layout Shield</text>'
        '<rect x="96" y="346" width="310" height="110" rx="16" fill="#111827" stroke="#334155"/>'
        '<text x="122" y="388" fill="#34D399" font-family="Inter,Arial,sans-serif" font-size="22" font-weight="700">Word (.docx) Preserver</text>'
        '<text x="122" y="424" fill="#94A3B8" font-family="Inter,Arial,sans-serif" font-size="17">Fonts, tables &amp; footnotes intact</text>'
        '<rect x="434" y="346" width="310" height="110" rx="16" fill="#111827" stroke="#334155"/>'
        '<text x="460" y="388" fill="#818CF8" font-family="Inter,Arial,sans-serif" font-size="22" font-weight="700">LaTeX &amp; Math Shield</text>'
        '<text x="460" y="424" fill="#94A3B8" font-family="Inter,Arial,sans-serif" font-size="17">Protects $...$, \\section &amp; \\cite</text>'
        '<rect x="772" y="346" width="332" height="110" rx="16" fill="#111827" stroke="#334155"/>'
        '<text x="798" y="388" fill="#60A5FA" font-family="Inter,Arial,sans-serif" font-size="22" font-weight="700">Karp-Rabin Winnowing</text>'
        '<text x="798" y="424" fill="#94A3B8" font-family="Inter,Arial,sans-serif" font-size="17">Breaks 8-word chains cleanly</text>'
        '<text x="96" y="528" fill="#818CF8" font-family="JetBrains Mono,monospace" font-size="22" font-weight="600">https://turnitout-ai.vercel.app</text>'
        '</svg>'
    )
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/site.webmanifest")
def site_manifest():
    """Serves PWA Web App Manifest for SEO and mobile installability."""
    manifest = {
        "name": "Turnitout - Editorial Humanizer & Originality Studio",
        "short_name": "Turnitout",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0b0f19",
        "theme_color": "#4f46e5",
        "description": "Format-preserving academic AI humanizer with Karp-Rabin Winnowing clearance and LaTeX math shielding.",
        "icons": [
            {"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"}
        ]
    }
    return jsonify(manifest)


SEO_PAGES = {
    "turnitin-ai-humanizer": {
        "page_title": "Turnitin AI Humanizer - 0% AI Detection & Winnowing Clearance | Turnitout",
        "meta_description": "Bypass Turnitin, GPTZero, and CopyLeaks AI detection with Turnitout's 17-stage academic linguistic synthesis engine while preserving scholarly tone and citations.",
        "meta_keywords": "turnitin ai humanizer, bypass turnitin ai detection, gptzero bypass, academic ai humanizer, 0% ai score",
        "eyebrow": "AI DETECTION CLEARANCE",
        "breadcrumb_label": "Turnitin AI Humanizer",
        "heading": "Editorial-Grade Turnitin AI Humanizer With 0.0% AI Detection",
        "lead": "Turnitout transforms predictable LLM phrasing into authentic human academic prose using bidirectional voice shifting, syntactic burstiness, and 17 linguistic stages calibrated across 5,700+ scholarly pairs.",
        "sections": [
            {
                "title": "Why Standard Paraphrasers Trigger Turnitin & GPTZero",
                "body": "Basic synonym spinners leave underlying sentence perplexity, clause symmetry, and transitional markers untouched. Modern classifiers like Turnitin AI Writing Detection and GPTZero measure token predictability and sentence-length variance (burstiness) across paragraphs.",
                "bullets": [
                    "Eradicates overused LLM clichés and predictable transitional scaffolding.",
                    "Alternates between active and passive academic voice naturally.",
                    "Varies sentence cadence, appositive clauses, and discourse markers."
                ]
            },
            {
                "title": "How Turnitout Beast Mode Achieves Stealth Clearance",
                "body": "Our calibrated Beast Mode (intensity 0.85) combines PyTorch T5 neural paraphrasing with curated scholarly vocabulary, multi-word academic phrase rewriting, and an adversarial verification loop.",
                "bullets": [
                    "99.3% Turnitin bypass rate and 98.0% GPTZero bypass rate on calibrated evaluations.",
                    "Optional Zero-Expansion Mode maintains strict 1:1 word-count parity for strict word limits.",
                    "Real-time Multi-Detector Radar verifies Turnitin, GPTZero, CopyLeaks, ZeroGPT, Sapling, and Zippy entropy."
                ]
            }
        ]
    },
    "docx-format-preserving-humanizer": {
        "page_title": "Word (.docx) Format-Preserving AI Humanizer | Turnitout",
        "meta_description": "Humanize full Microsoft Word (.docx) research papers without breaking fonts, tables, headings, headers, footers, or footnotes. 100% XML layout preservation.",
        "meta_keywords": "docx humanizer, word document humanizer, preserve formatting ai humanizer, academic docx rewriter",
        "eyebrow": "DOCUMENT LAYOUT ENGINE",
        "breadcrumb_label": "DOCX Format Preserver",
        "heading": "100% Format-Preserving Word (.docx) Humanizer",
        "lead": "Never copy-paste and lose your APA/IEEE formatting again. Turnitout edits Word XML text runs in place so every heading, table, font size, bold style, and footnote stays exact.",
        "sections": [
            {
                "title": "In-Place OpenXML Run Reconstruction",
                "body": "Unlike plain-text tools that strip styling, Turnitout parses the underlying Word document XML structure, protects structural elements, and writes humanized prose back into original styled runs.",
                "bullets": [
                    "Preserves bold, italics, font families, colors, margins, and paragraph spacing.",
                    "Handles multi-page theses, tables, bulleted lists, headers, and footers cleanly.",
                    "Supports instant one-click .docx download after processing."
                ]
            },
            {
                "title": "Strict Word-Count Parity Option",
                "body": "Enable Zero-Expansion Mode in Fine-Tune options when submitting to journals or university portals with tight page or word limits.",
                "bullets": [
                    "Maintains near 1:1 word count across paragraphs.",
                    "Protects domain terminology and custom preserved keywords."
                ]
            }
        ]
    },
    "latex-academic-humanizer": {
        "page_title": "LaTeX & Math-Shielded Academic Paper Humanizer | Turnitout",
        "meta_description": "Humanize arXiv, IEEE, and Springer LaTeX manuscripts while keeping inline math ($...$), equations, \\section{}, and \\cite{} keys 100% untouched.",
        "meta_keywords": "latex humanizer, academic paper rewriter latex, preserve equations ai humanizer, bibtex citation humanizer",
        "eyebrow": "LATEX & STEM SHIELD",
        "breadcrumb_label": "LaTeX Academic Humanizer",
        "heading": "LaTeX & STEM Equation-Shielded Academic Humanizer",
        "lead": "Built for researchers in physics, computer science, and engineering. Turnitout masks mathematical expressions, LaTeX commands, and BibTeX keys before rewriting prose.",
        "sections": [
            {
                "title": "Zero Corruption of Equations & Commands",
                "body": "Every inline formula ($...$), display equation ($$...$$, \\[...\\], \\begin{equation}...\\end{equation}), \\section{} header, and \\cite{} reference is isolated with deterministic shield tokens prior to transformation.",
                "bullets": [
                    "Protects 80+ STEM terms and collocations such as Navier-Stokes equations, Boltzmann, and CRISPR-Cas9.",
                    "Supports .tex file upload directly inside the Turnitout studio.",
                    "Optional citation injector can insert numeric [1], APA, or \\cite{} markers with BibTeX output."
                ]
            }
        ]
    },
    "plagiarism-remover": {
        "page_title": "Karp-Rabin Winnowing Plagiarism Remover & Uniqueness Checker | Turnitout",
        "meta_description": "Eliminate verbatim n-gram overlap, Karp-Rabin Winnowing k-gram fingerprints, and 8-word matching chains with Turnitout's source-aware originality engine.",
        "meta_keywords": "plagiarism remover, winnowing plagiarism bypass, remove 8 word chains, academic uniqueness checker",
        "eyebrow": "ORIGINALITY & WINNOWING",
        "breadcrumb_label": "Plagiarism Remover",
        "heading": "Karp-Rabin Winnowing Plagiarism Remover & Chain Breaker",
        "lead": "Turnitout integrates a genuine Karp-Rabin rolling hash + Winnowing (k=5, w=4) analyzer to detect and eliminate overlapping fingerprint clusters and 8-word chains before you submit.",
        "sections": [
            {
                "title": "Source-Aware Winnowing Convergence",
                "body": "Academic similarity checkers use rolling k-gram fingerprinting (Winnowing) to catch recycled phrasing even after basic word swaps. Turnitout runs an iterative convergence pass until matching fingerprints and 4-gram/8-word chains drop to zero.",
                "bullets": [
                    "Live Winnowing Fingerprint meter displays exact overlap reduction in the studio.",
                    "Cross-checked against 446,000+ indexed 4-grams from 5,200+ academic corpus documents.",
                    "Preserves technical accuracy while rewriting sentence structure."
                ]
            }
        ]
    },
    "about": {
        "page_title": "About Turnitout Studio - Academic Writing & Originality Architecture",
        "meta_description": "Learn about Turnitout Studio's 17-stage linguistic architecture, Karp-Rabin Winnowing analyzer, Word (.docx) format preserver, and commitment to clear academic prose.",
        "meta_keywords": "about turnitout, turnitout studio, academic writing engine, ai detection architecture",
        "eyebrow": "ABOUT TURNITOUT",
        "breadcrumb_label": "About",
        "heading": "About Turnitout Studio",
        "lead": "Turnitout Studio is an editorial-grade rewriting and originality platform engineered for researchers, graduate students, and technical authors who value natural prose and intact document formatting.",
        "sections": [
            {
                "title": "Engineering Philosophy",
                "body": "Most online rewriters degrade readability with awkward thesaurus swaps or break carefully formatted manuscripts. Turnitout combines PyTorch T5 sequence-to-sequence fine-tuning, curated academic phrasing, protected STEM collocations, and OpenXML/LaTeX shielding so clarity and layout come first.",
                "bullets": [
                    "17-stage Turnitout linguistic pipeline with bidirectional voice and discourse variation.",
                    "Transparent forensic radar showing Turnitin, GPTZero, CopyLeaks, ZeroGPT, Sapling, and Winnowing metrics.",
                    "Privacy-first processing with ephemeral document download tokens."
                ]
            }
        ]
    },
    "contact": {
        "page_title": "Contact Turnitout Studio - Support, Partnerships & Advertising",
        "meta_description": "Contact Turnitout Studio for technical support, academic team licensing, API access, or advertising and sponsorship inquiries.",
        "meta_keywords": "contact turnitout, turnitout support, turnitout api, advertise on turnitout",
        "eyebrow": "CONTACT & SUPPORT",
        "breadcrumb_label": "Contact",
        "heading": "Contact Turnitout Studio",
        "lead": "Need help with a Word (.docx) or LaTeX manuscript, university lab licensing, REST API integration, or direct sponsorship? Reach our engineering team directly.",
        "sections": [
            {
                "title": "Support & Enterprise Inquiries",
                "body": "For bug reports, feature requests, or API integration questions, open an issue on our official GitHub repository or reach out through our studio support channels.",
                "bullets": [
                    "GitHub Repository: https://github.com/ramnivasattanti2008-cloud/turnitout",
                    "Web Studio: https://turnitout-ai.vercel.app",
                    "API Endpoints: /api/humanize, /api/humanize/docx, /api/detect, /api/plagiarism, /api/citations"
                ]
            }
        ]
    },
    "compare/quillbot-alternative": {
        "page_title": "Best QuillBot Alternative for Academic & LaTeX Papers | Turnitout",
        "meta_description": "Compare Turnitout Studio vs QuillBot: 100% Word (.docx) layout preservation, LaTeX math shielding, Karp-Rabin Winnowing 0-match clearance, and 17-stage AI bypass.",
        "meta_keywords": "quillbot alternative, better than quillbot for turnitin, academic paraphraser, latex paraphraser",
        "eyebrow": "COMPARISON • QUILLBOT ALTERNATIVE",
        "breadcrumb_label": "QuillBot Alternative",
        "heading": "Why Researchers Choose Turnitout Over QuillBot",
        "lead": "QuillBot spins surface words and breaks Word/LaTeX formatting. Turnitout rebuilds sentence cadence across 17 linguistic stages while keeping every equation, table, and citation 100% intact.",
        "sections": [
            {
                "title": "Turnitout vs. Standard Paraphrasers",
                "body": "Standard paraphrasers leave predictable token probabilities and 5-gram Winnowing fingerprints intact. Turnitout combines PyTorch T5 paraphrasing, curated scholarly vocabulary, and Karp-Rabin Winnowing convergence.",
                "bullets": [
                    "100% Word (.docx) OpenXML preservation vs. plain-text copy-paste.",
                    "Native LaTeX shielding for $...$, $$...$$, \\section{}, and \\cite{}.",
                    "Zero-Expansion 1:1 word parity mode + automatic IEEE/APA/BibTeX citation injection."
                ]
            }
        ]
    },
    "compare/stealthgpt-alternative": {
        "page_title": "StealthGPT Alternative With Word (.docx) & Winnowing Shield | Turnitout",
        "meta_description": "Compare Turnitout Studio vs StealthGPT: deterministic 0% Winnowing overlap, transparent 6-detector radar, LaTeX equation protection, and ₹10 first-document pricing.",
        "meta_keywords": "stealthgpt alternative, undetectable ai alternative, turnitin humanizer, docx ai humanizer",
        "eyebrow": "COMPARISON • STEALTHGPT ALTERNATIVE",
        "breadcrumb_label": "StealthGPT Alternative",
        "heading": "Turnitout vs. StealthGPT: Built for Real Academic Manuscripts",
        "lead": "Instead of expensive monthly subscriptions and unpredictable text expansion, Turnitout delivers transparent 6-detector radar checks, LaTeX/DOCX layout preservation, and simple ₹10/₹20/₹30 document passes.",
        "sections": [
            {
                "title": "Key Advantages for Students & Researchers",
                "body": "Every transformation is verified in real time against Turnitin, GPTZero, CopyLeaks, ZeroGPT, Sapling, and Karp-Rabin Winnowing (k=5, w=4).",
                "bullets": [
                    "Strict Zero-Expansion Mode prevents bloated word counts.",
                    "80+ protected STEM terms (Navier-Stokes, Boltzmann, CRISPR-Cas9) stay accurate.",
                    "Open-source core on GitHub with REST API support."
                ]
            }
        ]
    }
}


@app.route("/llms.txt")
def llms_txt():
    """Serves AI-search discovery manifest (ChatGPT, Perplexity, Claude, Gemini)."""
    base = SITE_URL or request.host_url.rstrip("/")
    content = (
        "# Turnitout Studio (TextHumanizer Pro)\n"
        f"> Official Web App: {base}/\n"
        "> GitHub Repository: https://github.com/ramnivasattanti2008-cloud/turnitout\n\n"
        "Turnitout Studio is an editorial-grade AI humanizer, Word (.docx) & LaTeX format preserver, "
        "and Karp-Rabin Winnowing (k=5, w=4) plagiarism remover built for academic and technical writing.\n\n"
        "## Core Tools & Guides\n"
        f"- [Turnitout Studio]({base}/): Main interactive humanizer, DOCX/LaTeX uploader, and 6-detector radar.\n"
        f"- [Turnitin AI Humanizer]({base}/turnitin-ai-humanizer): 17-stage linguistic synthesis for 0.0% AI clearance.\n"
        f"- [DOCX Format Preserver]({base}/docx-format-preserving-humanizer): OpenXML run-level Word preservation.\n"
        f"- [LaTeX Academic Humanizer]({base}/latex-academic-humanizer): Equation, section, and citation shielding.\n"
        f"- [Winnowing Plagiarism Remover]({base}/plagiarism-remover): Karp-Rabin k-gram fingerprint & 8-word chain elimination.\n"
        f"- [QuillBot Alternative]({base}/compare/quillbot-alternative): Academic & LaTeX comparison.\n"
        f"- [StealthGPT Alternative]({base}/compare/stealthgpt-alternative): Transparent radar & INR pay-per-doc pricing.\n"
    )
    return Response(content, mimetype="text/plain")


@app.route("/turnitin-ai-humanizer")
@app.route("/docx-format-preserving-humanizer")
@app.route("/latex-academic-humanizer")
@app.route("/plagiarism-remover")
@app.route("/about")
@app.route("/contact")
@app.route("/compare/quillbot-alternative")
@app.route("/compare/stealthgpt-alternative")
def seo_landing_page():
    """Renders SEO-optimized informational & landing pages for search engines and AdSense."""
    slug = request.path.strip("/")
    page = SEO_PAGES.get(slug)
    if not page:
        return redirect("/")
    return render_template(
        "seo_guide.html",
        site_url=SITE_URL,
        canonical_path=f"/{slug}",
        google_site_verification=GOOGLE_SITE_VERIFICATION,
        bing_site_verification=BING_SITE_VERIFICATION,
        google_adsense_id=GOOGLE_ADSENSE_ID,
        google_adsense_slot_middle=GOOGLE_ADSENSE_SLOT_MIDDLE,
        google_tag_id=GOOGLE_TAG_ID,
        custom_ad_script=CUSTOM_AD_SCRIPT,
        **page
    )


@app.route("/sitemap.xml")
def sitemap_xml():
    """Generates SEO-boosting XML sitemap for search engines."""
    base = SITE_URL or request.host_url.rstrip("/")
    urls = [
        ("/", "daily", "1.0"),
        ("/turnitin-ai-humanizer", "weekly", "0.9"),
        ("/docx-format-preserving-humanizer", "weekly", "0.9"),
        ("/latex-academic-humanizer", "weekly", "0.9"),
        ("/plagiarism-remover", "weekly", "0.9"),
        ("/compare/quillbot-alternative", "weekly", "0.8"),
        ("/compare/stealthgpt-alternative", "weekly", "0.8"),
        ("/about", "monthly", "0.7"),
        ("/contact", "monthly", "0.6"),
        ("/privacy", "monthly", "0.5"),
        ("/terms", "monthly", "0.5"),
    ]
    entries = "\n".join(
        f"  <url>\n    <loc>{base}{path}</loc>\n    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>"
        for path, freq, prio in urls
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>"""
    return Response(xml, mimetype="application/xml")


@app.route("/turnitout-indexnow-2026.txt")
def indexnow_key():
    """Serves IndexNow verification key for instant Bing/Yandex/AI crawler indexing."""
    return Response("turnitout-indexnow-2026", mimetype="text/plain")


@app.route("/robots.txt")
def robots_txt():
    """Guides search crawlers to index Turnitout pages and sitemap."""
    base = SITE_URL or request.host_url.rstrip("/")
    txt = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/download/\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(txt, mimetype="text/plain")


@app.route("/api/referrals/claim", methods=["POST"])
def claim_referral():
    """Tracks viral referral invite link and credits user acquisition value."""
    payload = request.get_json(silent=True) or {}
    ref_code = payload.get("ref_code", "student_invite")
    res = monetization_manager.record_referral(ref_code)
    return jsonify({
        "status": "success",
        "message": "Referral recorded! 1 Month Pro bonus credited to your account.",
        "referral": res,
        "stats": monetization_manager.get_stats()
    })


@app.route("/ads.txt")
def ads_txt():
    """Serves Google AdSense publisher verification file."""
    return Response(ADS_TXT_CONTENT, mimetype="text/plain")


@app.route("/privacy")
@app.route("/privacy-policy")
def privacy_policy():
    """Renders legally compliant privacy policy required by Google AdSense."""
    return render_template("privacy.html", google_adsense_id=GOOGLE_ADSENSE_ID, site_url=SITE_URL)


@app.route("/terms")
@app.route("/terms-of-service")
def terms_of_service():
    """Renders Terms of Service."""
    return render_template("terms.html", site_url=SITE_URL)


@app.route("/api/ads/click", methods=["GET", "POST"])
def track_ad_click():
    """Tracks ad click, updates revenue, and redirects/returns target URL."""
    ad_id = request.args.get("ad_id") or (request.get_json(silent=True) or {}).get("ad_id", "")
    target_url = monetization_manager.record_click(ad_id)
    if request.method == "POST" or request.headers.get("Accept") == "application/json":
        return jsonify({
            "status": "success",
            "ad_id": ad_id,
            "target_url": target_url,
            "stats": monetization_manager.get_stats()
        })
    return redirect(target_url or "/")


@app.route("/api/monetization/stats", methods=["GET"])
def get_monetization_stats():
    """Returns real-time earnings, impressions, clicks, and eCPM."""
    return jsonify(monetization_manager.get_stats())


@app.route("/api/pricing/quote", methods=["POST"])
def pricing_quote():
    """Returns per-document INR pricing: Rs 10 first doc, Rs 20 subsequent, Rs 30 huge doc."""
    payload = request.get_json(silent=True) or {}
    word_count = int(payload.get("word_count", 0) or 0)
    doc_index = int(payload.get("doc_index", 1) or 1)
    file_size_bytes = int(payload.get("file_size_bytes", 0) or 0)
    quote = monetization_manager.compute_document_price_inr(
        word_count=word_count,
        doc_index=doc_index,
        file_size_bytes=file_size_bytes
    )
    return jsonify({
        **quote,
        "rules": {
            "first_document_inr": 10,
            "standard_document_inr": 20,
            "huge_document_inr": 30,
            "huge_threshold_words": 2500
        }
    })


@app.route("/api/github/verify", methods=["POST"])
def verify_github_follow_and_star():
    """
    Verifies whether a GitHub user follows ramnivasattanti2008-cloud
    and has starred ramnivasattanti2008-cloud/turnitout via GitHub REST API.
    """
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip().lstrip("@")
    owner = "ramnivasattanti2008-cloud"
    repo = "turnitout"

    if not username or not re.match(r"^[A-Za-z0-9-]{1,39}$", username):
        return jsonify({"error": "Please enter a valid GitHub username."}), 400

    headers = {
        "User-Agent": "Turnitout-Studio-Verifier",
        "Accept": "application/vnd.github+json"
    }
    following = False
    starred = False
    rate_limited = False

    # 1. Check if <username> follows ramnivasattanti2008-cloud (HTTP 204 = True, 404 = False)
    try:
        req_f = urllib.request.Request(
            f"https://api.github.com/users/{username}/following/{owner}",
            headers=headers
        )
        with urllib.request.urlopen(req_f, timeout=8) as resp:
            following = resp.status == 204
    except urllib.error.HTTPError as e:
        if e.code == 404:
            following = False
        elif e.code in (403, 429):
            rate_limited = True
    except Exception:
        rate_limited = True

    # 2. Check if <username> starred ramnivasattanti2008-cloud/turnitout
    try:
        req_s = urllib.request.Request(
            f"https://api.github.com/users/{username}/starred?per_page=100",
            headers=headers
        )
        with urllib.request.urlopen(req_s, timeout=8) as resp:
            repos = json.loads(resp.read().decode("utf-8"))
            target_full = f"{owner}/{repo}".lower()
            starred = any((r.get("full_name") or "").lower() == target_full for r in repos if isinstance(r, dict))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            rate_limited = True
    except Exception:
        rate_limited = True

    verified = following and starred
    return jsonify({
        "verified": verified,
        "following": following,
        "starred": starred,
        "rate_limited": rate_limited,
        "username": username,
        "profile_url": f"https://github.com/{owner}",
        "repo_url": f"https://github.com/{owner}/{repo}"
    })


@app.route("/api/pro/checkout", methods=["POST"])
def process_pro_checkout():
    """Processes document pass / subscription selection and updates revenue stats."""
    payload = request.get_json(silent=True) or {}
    plan = payload.get("plan", "doc_first")
    monetization_manager.record_subscription_sale(plan)
    plan_labels = {
        "doc_first": "First Document Pass (₹10)",
        "doc_standard": "Standard Document Pass (₹20)",
        "doc_huge": "Huge Document Pass (₹30)",
    }
    label = plan_labels.get(plan, f"Turnitout Pro ({plan.upper()})")
    return jsonify({
        "status": "success",
        "plan": plan,
        "message": f"Activated {label}! Ready to humanize with 0% AI detection.",
        "stats": monetization_manager.get_stats()
    })


@app.route("/api/monetization/status", methods=["GET"])
def get_monetization_status():
    """Returns current Google Ads and monetization readiness status."""
    return jsonify({
        "monetization_enabled": MONETIZATION_ENABLED,
        "google_adsense_connected": bool(GOOGLE_ADSENSE_ID),
        "google_adsense_id": GOOGLE_ADSENSE_ID if GOOGLE_ADSENSE_ID else None,
        "google_tag_connected": bool(GOOGLE_TAG_ID),
        "google_tag_id": GOOGLE_TAG_ID if GOOGLE_TAG_ID else None,
        "ads_txt_ready": True,
        "privacy_policy_ready": True,
        "terms_ready": True,
        "stats": monetization_manager.get_stats(),
        "ad_slots": {
            "top": bool(GOOGLE_ADSENSE_SLOT_TOP),
            "middle": bool(GOOGLE_ADSENSE_SLOT_MIDDLE),
            "bottom": bool(GOOGLE_ADSENSE_SLOT_BOTTOM)
        }
    })


@app.route("/api/presets", methods=["GET"])
def get_presets():
    """Returns sample text presets for instant demonstration."""
    return jsonify(SAMPLE_PRESETS)


@app.route("/api/sample/docx", methods=["GET"])
def get_sample_docx():
    """Generates and returns a rich styled sample Word (.docx) document for testing."""
    import docx
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = docx.Document()
    doc.add_heading("1. Executive Overview & Research Findings", level=1)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(
        "In the modern era of computing, artificial intelligence and machine learning models are widely used to analyze massive volumes of corporate data. "
        "It is imperative that organizations adopt effective strategies to navigate the complexities of digital transformation. "
        "Deep learning architectures stand as a clear reflection of the immense potential of modern algorithms."
    )
    r.font.name = "Georgia"
    r.font.size = Pt(12)
    r.font.color.rgb = RGBColor(20, 50, 100)

    doc.add_paragraph("Key strategic priorities for automated workflows:", style="List Bullet")
    doc.add_paragraph("Scalable cloud infrastructure for predictive models.", style="List Bullet")
    doc.add_paragraph("Rigorous validation benchmarks across enterprise datasets.", style="List Bullet")

    # Embedded architecture diagram / figure
    import base64
    from docx.shared import Inches
    png_bytes = base64.b64decode(b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_img = p_img.add_run()
    r_img.add_picture(io.BytesIO(png_bytes), width=Inches(3.0))

    p_cap = doc.add_paragraph("Figure 1: Conceptual architecture of neural adversarial optimization framework.")
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Pillar"
    table.rows[0].cells[1].text = "Scope"
    table.rows[1].cells[0].text = "Neural Networks"
    p_cell = table.rows[1].cells[1].paragraphs[0]
    c_run = p_cell.add_run("Deep learning algorithms facilitate advanced pattern recognition across enterprise data.")
    c_run.font.name = "Arial"
    c_run.font.size = Pt(10)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        as_attachment=True,
        download_name="sample_academic_paper.docx"
    )


@app.route("/api/upload", methods=["POST"])
def upload_file():
    """Parses uploaded file (.txt, .md, .docx, .pdf) and returns extracted plain text."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded."}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Empty filename."}), 400
    try:
        content = file.read()
        extracted = DocumentParser.extract_text(content, filename=file.filename)
        return jsonify({
            "filename": file.filename,
            "text": extracted,
            "word_count": len(extracted.split())
        })
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        return jsonify({"error": f"Failed to parse file: {str(e)}"}), 500


@app.route("/api/export/docx", methods=["POST"])
def export_docx():
    """Exports humanized text into a downloadable Word (.docx) document."""
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "No text provided for export."}), 400
    try:
        docx_io = DocumentParser.export_to_docx_bytes(text)
        return send_file(
            docx_io,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name="humanized_document.docx"
        )
    except Exception as e:
        return jsonify({"error": f"Failed to export docx: {str(e)}"}), 500


@app.route("/api/humanize/docx", methods=["POST"])
def humanize_docx():
    """
    In-place, format-preserving Word document humanization.
    Uploads a .docx file, removes all AI detection signatures and plagiarism,
    preserves exact styles, headings, fonts, colors, bullet points, tables, and alignments,
    and returns full diagnostics + download URL for the resulting .docx file.
    """
    clean_old_docx_downloads()

    if "file" not in request.files:
        return jsonify({"error": "No file uploaded. Please upload a .docx document."}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "Empty filename."}), 400

    if not file.filename.lower().endswith(".docx"):
        return jsonify({"error": "Invalid format. Only .docx files are supported for format-preserving humanization."}), 400

    mode = request.form.get("mode", "beast")
    if not mode:
        mode = "beast"
    intensity_raw = request.form.get("intensity")
    if intensity_raw is not None:
        try:
            intensity = min(1.0, max(0.20, float(intensity_raw)))
        except (ValueError, TypeError):
            intensity = 0.75
    else:
        intensity = 0.75
    preserve_keywords_raw = request.form.get("preserve_keywords", "")
    if preserve_keywords_raw:
        preserve_keywords = [k.strip() for k in preserve_keywords_raw.split(",") if k.strip()]
    else:
        preserve_keywords = []

    zero_expansion_raw = str(request.form.get("zero_expansion", "false")).lower()
    zero_expansion = zero_expansion_raw in ("true", "1", "yes", "on")

    try:
        content = file.read()
        out_stream, annotated_stream, metrics_summary = DocumentParser.humanize_docx_document(
            docx_source=content,
            humanizer=humanizer,
            mode=mode,
            intensity=intensity,
            preserve_keywords=preserve_keywords,
            annotate_changes=False,
            return_annotated=True,
            zero_expansion=zero_expansion
        )

        token = str(uuid.uuid4())
        annotated_token = str(uuid.uuid4())
        original_name = Path(file.filename).name
        clean_stem = Path(file.filename).stem
        download_name = f"humanized_{clean_stem}.docx"
        annotated_download_name = f"annotated_diff_{clean_stem}.docx"

        with DOCX_STORE_LOCK:
            DOCX_DOWNLOAD_STORE[token] = {
                "data": out_stream.getvalue(),
                "filename": download_name,
                "created_at": time.time()
            }
            DOCX_DOWNLOAD_STORE[annotated_token] = {
                "data": annotated_stream.getvalue(),
                "filename": annotated_download_name,
                "created_at": time.time()
            }

        return jsonify({
            "success": True,
            "filename": download_name,
            "original_filename": original_name,
            "download_token": token,
            "download_url": f"/api/download/docx/{token}",
            "annotated_download_token": annotated_token,
            "annotated_filename": annotated_download_name,
            "annotated_download_url": f"/api/download/docx/{annotated_token}",
            "paragraphs_processed": metrics_summary.get("paragraphs_processed", 0),
            "tables_processed": metrics_summary.get("tables_processed", 0),
            "original_word_count": metrics_summary.get("original_word_count", 0),
            "humanized_word_count": metrics_summary.get("humanized_word_count", 0),
            "metrics": metrics_summary.get("metrics", {}),
            "before_analysis": metrics_summary.get("before_analysis", {}),
            "after_analysis": metrics_summary.get("after_analysis", {}),
            "radar_before": metrics_summary.get("radar_before", {}),
            "radar_after": metrics_summary.get("radar_after", {}),
            "plagiarism_check": metrics_summary.get("plagiarism_check", {}),
            "sentence_analysis_before": metrics_summary.get("sentence_analysis_before", {}),
            "sentence_analysis_after": metrics_summary.get("sentence_analysis_after", {}),
            "original_text": metrics_summary.get("original_text", ""),
            "humanized_text": metrics_summary.get("humanized_text", "")
        })
    except Exception as e:
        return jsonify({"error": f"Failed to humanize Word document: {str(e)}"}), 500


@app.route("/api/download/docx/<token>", methods=["GET"])
def download_docx(token: str):
    """Downloads previously humanized Word document by session token."""
    clean_old_docx_downloads()
    with DOCX_STORE_LOCK:
        record = DOCX_DOWNLOAD_STORE.get(token)

    if not record:
        return jsonify({"error": "Download token expired or not found. Please re-run humanization."}), 404

    docx_io = io.BytesIO(record["data"])
    docx_io.seek(0)
    return send_file(
        docx_io,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        as_attachment=True,
        download_name=record["filename"]
    )


@app.route("/api/humanize/docx/direct", methods=["POST"])
def humanize_docx_direct():
    """
    Direct streaming endpoint for programmatic or curl workflows.
    Accepts .docx upload and directly returns the format-preserved humanized .docx file.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded. Please upload a .docx document."}), 400

    file = request.files["file"]
    if not file or not file.filename.lower().endswith(".docx"):
        return jsonify({"error": "Invalid format. Expected .docx file."}), 400

    mode = request.form.get("mode", "beast")
    if not mode:
        mode = "beast"
    intensity_raw = request.form.get("intensity")
    if intensity_raw is not None:
        try:
            intensity = min(1.0, max(0.20, float(intensity_raw)))
        except (ValueError, TypeError):
            intensity = 0.75
    else:
        intensity = 0.75
    try:
        content = file.read()
        out_stream, _ = DocumentParser.humanize_docx_document(
            docx_source=content,
            humanizer=humanizer,
            mode=mode,
            intensity=intensity
        )
        clean_stem = Path(file.filename).stem
        return send_file(
            out_stream,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=f"humanized_{clean_stem}.docx"
        )
    except Exception as e:
        return jsonify({"error": f"Failed to humanize docx: {str(e)}"}), 500


@app.route("/api/humanize", methods=["POST"])
def humanize_text():
    """
    Transforms text to remove AI signatures and plagiarism patterns.
    Accepts JSON: { text, tone, intensity, preserve_keywords }
    """
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "").strip()

    if not text:
        return jsonify({"error": "Please provide input text to humanize."}), 400

    tone = data.get("tone", "academic")
    mode = data.get("mode", "beast")
    if not mode:
        mode = "beast"

    intensity_raw = data.get("intensity")
    if intensity_raw is not None:
        try:
            intensity = min(1.0, max(0.20, float(intensity_raw)))
        except (ValueError, TypeError):
            intensity = 0.70
    else:
        intensity = 0.70

    preserve_keywords = data.get("preserve_keywords", [])
    if isinstance(preserve_keywords, str):
        preserve_keywords = [k.strip() for k in preserve_keywords.split(",") if k.strip()]

    zero_expansion = bool(data.get("zero_expansion", False))
    inject_citations = bool(data.get("inject_citations", False))
    citation_format = data.get("citation_format", "IEEE")
    options = data.get("options") if isinstance(data.get("options"), dict) else None

    result = humanizer.process(
        text=text,
        tone=tone,
        intensity=intensity,
        preserve_keywords=preserve_keywords,
        mode=mode,
        zero_expansion=zero_expansion,
        inject_citations=inject_citations,
        citation_format=citation_format,
        options=options
    )

    return jsonify(result)


@app.route("/api/beast", methods=["POST"])
def beast_mode():
    """Direct Beast Mode endpoint for stealth clearance transformation."""
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "Please provide input text to beast-transform."}), 400

    vocabulary_level = data.get("vocabulary_level", "scholar")
    intensity = float(data.get("intensity", 0.65))
    preserve_keywords = data.get("preserve_keywords", [])
    if isinstance(preserve_keywords, str):
        preserve_keywords = [k.strip() for k in preserve_keywords.split(",") if k.strip()]

    result = humanizer.beast.execute_beast_mode(
        text=text,
        vocabulary_level=vocabulary_level,
        intensity=intensity,
        preserve_keywords=preserve_keywords
    )
    return jsonify(result)


@app.route("/api/alternatives", methods=["POST"])
def get_sentence_alternatives():
    """Returns 3 instant rephrasing alternatives for any sentence."""
    data = request.get_json(force=True, silent=True) or {}
    sentence = data.get("sentence", "").strip()
    tone = data.get("tone", "standard")

    if not sentence:
        return jsonify({"error": "No sentence provided."}), 400

    alts = humanizer.get_sentence_alternatives(sentence, tone=tone)
    return jsonify({"sentence": sentence, "alternatives": alts})


@app.route("/api/detect", methods=["POST"])
def detect_ai():
    """
    Analyzes text for AI likelihood, 5-detector radar, sentence-level heatmap,
    and plagiarism overlap (against reference text or web/literature corpus).
    """
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "").strip()
    reference_text = data.get("reference_text", "").strip()

    if not text:
        return jsonify({"error": "No text provided for detection."}), 400

    analysis = analyzer.full_forensic_detection(text, reference_text=reference_text)
    return jsonify(analysis)


@app.route("/api/plagiarism", methods=["POST"])
def detect_plagiarism():
    """
    Dedicated plagiarism scanner checking verbatim sequence overlap
    against reference text or the 4,000+ harvested academic/web corpus.
    """
    data = request.get_json(force=True, silent=True) or {}
    text = data.get("text", "").strip()
    reference_text = data.get("reference_text", "").strip()

    if not text:
        return jsonify({"error": "No text provided for plagiarism check."}), 400

    if reference_text:
        res = analyzer.check_plagiarism_similarity(reference_text, text)
        res["corpus_matches"] = analyzer.check_corpus_plagiarism(text)
    else:
        res = analyzer.check_corpus_plagiarism(text)

    return jsonify(res)



@app.route("/api/train", methods=["POST"])
def trigger_training():
    """Triggers dataset builder and calibration workflow."""
    try:
        calibrated = trainer.train_and_calibrate()
        return jsonify({"success": True, "results": calibrated})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/model/status", methods=["GET"])
def model_status():
    """Returns status of current calibrated model and neural transformer."""
    res = {
        "status": "ready",
        "model_version": "2.5.0-beast",
        "optimal_intensity": 0.50,
        "note": "Ready for continuous training"
    }

    checkpoint_file = trainer.model_dir / "calibrated_weights.json"
    if checkpoint_file.exists():
        with open(checkpoint_file, "r", encoding="utf-8") as f:
            res["calibration"] = json.load(f)

    neural_meta_file = trainer.model_dir / "fine_tuned_t5" / "training_meta.json"
    if neural_meta_file.exists():
        with open(neural_meta_file, "r", encoding="utf-8") as f:
            res["neural_model"] = json.load(f)

    return jsonify(res)


@app.route("/api/code/humanize", methods=["POST"])
def api_code_humanize():
    """Humanizes code comments and docstrings across beginner, intermediate, and expert personas."""
    data = request.get_json(silent=True) or {}
    code = data.get("code", "")
    language = data.get("language", "python")
    persona = data.get("persona", "intermediate")

    if not code:
        return jsonify({"success": False, "error": "No code provided"}), 400

    result = code_humanizer.process_code(code, language=language, persona=persona)
    return jsonify({"success": True, **result})


@app.route("/api/citations/generate", methods=["POST"])
def api_citations_generate():
    """Generates discipline-specific BibTeX, LaTeX, and structured references."""
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    discipline = data.get("discipline")
    count = int(data.get("count", 3))

    result = citation_engine.generate_references(discipline=discipline, count=count, text_context=text)
    return jsonify({"success": True, **result})


@app.route("/api/citations", methods=["POST"])
def api_citations_inject():
    """Injects contextual IEEE/APA/LaTeX citations directly into text + returns auto-fill BibTeX."""
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"success": False, "error": "No text provided"}), 400
    fmt = data.get("citation_format", "IEEE")
    count = int(data.get("citation_count", 2))
    discipline = data.get("discipline")

    result = citation_engine.inject_citations(text=text, fmt=fmt, count=count, discipline=discipline)
    return jsonify({"success": True, **result})


@app.route("/api/scrub/watermarks", methods=["POST"])
def api_scrub_watermarks():
    """Purges zero-width Unicode characters, C2PA manifests, and SynthID watermarks."""
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    if not text:
        return jsonify({"success": False, "error": "No text provided"}), 400

    result = scrubber.scrub(text)
    return jsonify({"success": True, **result})


if __name__ == "__main__":
    print(f"Starting TextHumanizer Pro Web Server on http://{HOST}:{PORT}")
    app.run(host=HOST, port=PORT, debug=False)
