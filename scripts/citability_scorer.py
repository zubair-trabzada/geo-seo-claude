#!/usr/bin/env python3
"""
Citability Scorer — Analyzes content blocks for AI citation readiness.
Scores passages based on how likely AI models are to cite them.

Based on research showing optimal AI-cited passages are:
- 134-167 words long
- Self-contained (extractable without context)
- Fact-rich with specific statistics
- Structured with clear answer patterns
"""

import sys
import json
import re
from typing import Optional

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("ERROR: Required packages not installed. Run: pip install -r requirements.txt")
    sys.exit(1)


# Language-dependent patterns. To support another language, add a key here.
PATTERNS = {
    "en": {
        # "X is a...", "X refers to...", "X means..."
        "definition": [
            r"\b\w+\s+is\s+(?:a|an|the)\s",
            r"\b\w+\s+refers?\s+to\s",
            r"\b\w+\s+means?\s",
            r"\b\w+\s+(?:can be |are )?defined\s+as\s",
            r"\bin\s+(?:simple|other)\s+(?:terms|words)\s*,",
        ],
        "early_answer": r"\b(?:is|are|was|were|means?|refers?)\b",
        "magnitude": r"\d+\s+(?:million|billion|thousand)",
        "attribution": r"(?:according to|research shows|studies? (?:show|indicate|suggest|found)|data (?:shows|indicates|suggests))",
        "pronouns": r"\b(?:it|they|them|their|this|that|these|those|he|she|his|her)\b",
        "sequence": r"(?:first|second|third|finally|additionally|moreover|furthermore)",
        "step": r"\b(?:step|tip|point)\s+\d+",
        "counted": r"users|customers|pages|sites|companies|businesses|people|percent|times|x\b",
        "source": r"(?:according to|per|from|by)\s+[A-Z]",
        "original": r"(?:our (?:research|study|data|analysis|survey|findings)|we (?:found|discovered|analyzed|surveyed|measured))",
        "example": r"(?:case study|for example|for instance|in practice|real-world|hands-on)",
        "tool": r"(?:using|with|via|through)\s+[A-Z][a-z]+",
    },
    "es": {
        # "X es un...", "X se refiere a...", "X significa..."
        "definition": [
            r"\b\w+\s+es\s+(?:un|una|el|la)\s",
            r"\b\w+\s+son\s+(?:unos|unas|los|las)\s",
            r"\b\w+\s+se\s+refieren?\s+a\s",
            r"\b\w+\s+significan?\s",
            r"\b\w+\s+consisten?\s+en\s",
            r"\b(?:se\s+definen?|pueden?\s+definirse|se\s+conocen?)\s+como\s",
            r"\b(?:en\s+(?:pocas|otras)\s+palabras|dicho\s+de\s+otro\s+modo|es\s+decir)\s*,",
        ],
        "early_answer": r"\b(?:es|son|era|eran|fue|fueron|significan?|se\s+refieren?|consisten?\s+en)\b",
        "magnitude": r"\d+\s+(?:mil|mill[oó]n(?:es)?|bill[oó]n(?:es)?)\b",
        "attribution": r"(?:según|de acuerdo con|la investigación (?:muestra|demuestra|indica)|(?:el estudio|los estudios) (?:muestran?|indican?|sugieren?|demuestran?|revelan?|concluyen?)|los datos (?:muestran|indican|sugieren|revelan))",
        "pronouns": r"\b(?:él|ella|ellos|ellas|esto|eso|aquello|est[eao]s?|es[eao]s?|aquel|aquell[ao]s?|sus?)\b",
        "sequence": r"(?:primero|en primer lugar|segundo|en segundo lugar|tercero|por último|finalmente|además|asimismo|por otra parte)",
        "step": r"\b(?:paso|consejo|punto)\s+\d+",
        "counted": r"usuarios|clientes|páginas|sitios|empresas|negocios|personas|por ciento|veces",
        "source": r"(?:[Ss]egún|[Dd]e acuerdo con|[Ff]uente:)\s+(?:el |la |los |las )?[A-ZÁÉÍÓÚÑ]",
        "original": r"(?:nuestr[oa]s? (?:investigación|estudio|datos|análisis|encuesta|resultados|hallazgos)|(?:encontramos|descubrimos|analizamos|encuestamos|medimos|comprobamos)|hemos (?:encontrado|descubierto|analizado|encuestado|medido|comprobado))",
        "example": r"(?:caso de estudio|caso práctico|caso de éxito|caso real|por ejemplo|en la práctica|en el mundo real)",
        "tool": r"(?:usando|utilizando|con|mediante|a través de)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+",
    },
}

# Language-independent patterns ("25%" / "25 %", "$1,200" / "1.200 €").
PERCENT = r"\d+(?:[.,]\d+)?\s?%"
MONEY = r"[$€£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|euros?\b)"
PROPER_NOUN = r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+)*\b"


def detect_lang(html_lang: Optional[str], text: str = "") -> str:
    """Pick a PATTERNS key from <html lang>, falling back to stopword counts."""
    if html_lang:
        code = html_lang.strip().lower()[:2]
        return code if code in PATTERNS else "en"
    es = len(re.findall(r"\b(?:el|los|las|que|del|una|con|para)\b", text, re.IGNORECASE))
    en = len(re.findall(r"\b(?:the|of|and|to|is|with|for|that)\b", text, re.IGNORECASE))
    return "es" if es > en else "en"


def score_passage(text: str, heading: Optional[str] = None, lang: str = "en") -> dict:
    """Score a single passage for AI citability (0-100)."""
    p = PATTERNS.get(lang, PATTERNS["en"])
    words = text.split()
    word_count = len(words)

    scores = {
        "answer_block_quality": 0,
        "self_containment": 0,
        "structural_readability": 0,
        "statistical_density": 0,
        "uniqueness_signals": 0,
    }

    # === 1. Answer Block Quality (30%) ===
    abq_score = 0

    # Check for definition patterns ("X is...", "X refers to...", "X means...")
    for pattern in p["definition"]:
        if re.search(pattern, text, re.IGNORECASE):
            abq_score += 15
            break

    # Check if answer appears early (first 60 words)
    first_60_words = " ".join(words[:60])
    if any(
        re.search(pat, first_60_words, re.IGNORECASE)
        for pat in [p["early_answer"], PERCENT, MONEY, p["magnitude"]]
    ):
        abq_score += 15

    # Question-based heading bonus
    if heading and heading.endswith("?"):
        abq_score += 10

    # Clear, direct sentence structure
    sentences = re.split(r"[.!?]+", text)
    short_clear_sentences = sum(
        1 for s in sentences if 5 <= len(s.split()) <= 25
    )
    if sentences:
        clarity_ratio = short_clear_sentences / len(sentences)
        abq_score += int(clarity_ratio * 10)

    # Has specific, quotable claim
    if re.search(p["attribution"], text, re.IGNORECASE):
        abq_score += 10

    scores["answer_block_quality"] = min(abq_score, 30)

    # === 2. Self-Containment (25%) ===
    sc_score = 0

    # Optimal word count (134-167 words)
    if 134 <= word_count <= 167:
        sc_score += 10
    elif 100 <= word_count <= 200:
        sc_score += 7
    elif 80 <= word_count <= 250:
        sc_score += 4
    elif word_count < 30 or word_count > 400:
        sc_score += 0
    else:
        sc_score += 2

    # Low pronoun density (fewer pronouns = more self-contained)
    pronoun_count = len(re.findall(p["pronouns"], text, re.IGNORECASE))
    if word_count > 0:
        pronoun_ratio = pronoun_count / word_count
        if pronoun_ratio < 0.02:
            sc_score += 8
        elif pronoun_ratio < 0.04:
            sc_score += 5
        elif pronoun_ratio < 0.06:
            sc_score += 3

    # Contains named entities (proper nouns, brands, specific terms)
    proper_nouns = len(re.findall(PROPER_NOUN, text))
    if proper_nouns >= 3:
        sc_score += 7
    elif proper_nouns >= 1:
        sc_score += 4

    scores["self_containment"] = min(sc_score, 25)

    # === 3. Structural Readability (20%) ===
    sr_score = 0

    # Sentence count and length distribution
    if sentences:
        avg_sentence_length = word_count / len(sentences)
        if 10 <= avg_sentence_length <= 20:
            sr_score += 8
        elif 8 <= avg_sentence_length <= 25:
            sr_score += 5
        else:
            sr_score += 2

    # Contains list-like structures
    if re.search(p["sequence"], text, re.IGNORECASE):
        sr_score += 4

    # Contains numbered items or bullet-like content
    if re.search(r"\d+[\.\)]\s|" + p["step"], text, re.IGNORECASE):
        sr_score += 4

    # Paragraph breaks (indicates structure)
    if "\n" in text:
        sr_score += 4

    scores["structural_readability"] = min(sr_score, 20)

    # === 4. Statistical Density (15%) ===
    sd_score = 0

    # Percentages
    pct_count = len(re.findall(PERCENT, text))
    sd_score += min(pct_count * 3, 6)

    # Money amounts
    dollar_count = len(re.findall(MONEY, text))
    sd_score += min(dollar_count * 3, 5)

    # Other numbers with context
    number_count = len(re.findall(r"\b\d[\d.,]*\s+(?:" + p["counted"] + ")", text, re.IGNORECASE))
    sd_score += min(number_count * 2, 4)

    # Year references (indicates timeliness)
    year_count = len(re.findall(r"\b20(?:2[3-6]|1\d)\b", text))
    if year_count > 0:
        sd_score += 2

    # Named sources
    source_patterns = [
        p["source"],
        r"(?:Gartner|Forrester|McKinsey|Harvard|Stanford|MIT|Google|Microsoft|OpenAI|Anthropic|Statista|Eurostat|INE|OCDE)\b",
        r"\([A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+\d{4})?\)",
    ]
    for pattern in source_patterns:
        if re.search(pattern, text):
            sd_score += 2

    scores["statistical_density"] = min(sd_score, 15)

    # === 5. Uniqueness Signals (10%) ===
    us_score = 0

    # Original data indicators
    if re.search(p["original"], text, re.IGNORECASE):
        us_score += 5

    # Case study or example indicators
    if re.search(p["example"], text, re.IGNORECASE):
        us_score += 3

    # Specific tool/product mentions (shows practical experience)
    if re.search(p["tool"], text):
        us_score += 2

    scores["uniqueness_signals"] = min(us_score, 10)

    # === Calculate total ===
    total = sum(scores.values())

    # Determine grade
    if total >= 80:
        grade = "A"
        label = "Highly Citable"
    elif total >= 65:
        grade = "B"
        label = "Good Citability"
    elif total >= 50:
        grade = "C"
        label = "Moderate Citability"
    elif total >= 35:
        grade = "D"
        label = "Low Citability"
    else:
        grade = "F"
        label = "Poor Citability"

    return {
        "heading": heading,
        "word_count": word_count,
        "total_score": total,
        "grade": grade,
        "label": label,
        "breakdown": scores,
        "preview": " ".join(words[:30]) + ("..." if word_count > 30 else ""),
    }


def analyze_page_citability(url: str, lang: Optional[str] = None) -> dict:
    """Analyze all content blocks on a page for citability."""
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            },
            timeout=30,
        )
        response.raise_for_status()
    except Exception as e:
        return {"error": f"Failed to fetch page: {str(e)}"}

    soup = BeautifulSoup(response.text, "lxml")
    if lang not in PATTERNS:
        lang = detect_lang(soup.html.get("lang") if soup.html else None, soup.get_text(" "))

    # Remove non-content elements
    for element in soup.find_all(
        ["script", "style", "nav", "footer", "header", "aside", "form"]
    ):
        element.decompose()

    # Extract content blocks
    blocks = []
    current_heading = "Introduction"
    current_paragraphs = []

    for element in soup.find_all(["h1", "h2", "h3", "h4", "p", "ul", "ol", "table"]):
        if element.name.startswith("h"):
            # Save previous section
            if current_paragraphs:
                combined = " ".join(current_paragraphs)
                if len(combined.split()) >= 20:
                    blocks.append(
                        {"heading": current_heading, "content": combined}
                    )
            current_heading = element.get_text(strip=True)
            current_paragraphs = []
        else:
            text = element.get_text(strip=True)
            if text and len(text.split()) >= 5:
                current_paragraphs.append(text)

    # Last block
    if current_paragraphs:
        combined = " ".join(current_paragraphs)
        if len(combined.split()) >= 20:
            blocks.append({"heading": current_heading, "content": combined})

    # Score each block
    scored_blocks = []
    for block in blocks:
        score = score_passage(block["content"], block["heading"], lang)
        scored_blocks.append(score)

    # Calculate page-level metrics
    if scored_blocks:
        avg_score = sum(b["total_score"] for b in scored_blocks) / len(scored_blocks)
        top_blocks = sorted(scored_blocks, key=lambda x: x["total_score"], reverse=True)[:5]
        bottom_blocks = sorted(scored_blocks, key=lambda x: x["total_score"])[:5]

        # Optimal passage count (134-167 words)
        optimal_count = sum(
            1 for b in scored_blocks if 134 <= b["word_count"] <= 167
        )
    else:
        avg_score = 0
        top_blocks = []
        bottom_blocks = []
        optimal_count = 0

    # Grade distribution
    grade_dist = {"A": 0, "B": 0, "C": 0, "D": 0, "F": 0}
    for block in scored_blocks:
        grade_dist[block["grade"]] += 1

    return {
        "url": url,
        "language": lang,
        "total_blocks_analyzed": len(scored_blocks),
        "average_citability_score": round(avg_score, 1),
        "optimal_length_passages": optimal_count,
        "grade_distribution": grade_dist,
        "top_5_citable": top_blocks,
        "bottom_5_citable": bottom_blocks,
        "all_blocks": scored_blocks,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python citability_scorer.py <url> [lang]")
        print("lang: " + "|".join(PATTERNS) + " (default: detected from the page)")
        print("Returns JSON with citability analysis for all content blocks.")
        sys.exit(1)

    url = sys.argv[1]
    result = analyze_page_citability(url, sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(result, indent=2, default=str))
