"""
Tests for language-aware citability scoring in citability_scorer.py.

The scorer's patterns ("X is a...", "according to...") were English-only, so
equivalent Spanish content scored far lower than its English counterpart.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from citability_scorer import detect_lang, score_passage  # noqa: E402

EN = (
    "A content delivery network is a distributed system of servers that caches "
    "web content close to end users. According to Gartner, 73% of companies "
    "adopted one in 2025, saving $4,500 per month on average. For example, our "
    "research found 1,200 sites using Cloudflare loaded 40% faster."
)
ES = (
    "Una red de distribución de contenidos es un sistema distribuido de servidores "
    "que almacena contenido web cerca de los usuarios finales. Según Gartner, el 73 % "
    "de las empresas adoptó una en 2025, con un ahorro medio de 4.500 € al mes. Por "
    "ejemplo, nuestro estudio encontró que 1.200 sitios usando Cloudflare cargaban un 40 % más rápido."
)


def test_spanish_scores_like_english():
    en = score_passage(EN, "What is a CDN?", "en")
    es = score_passage(ES, "¿Qué es una CDN?", "es")
    assert abs(en["total_score"] - es["total_score"]) <= 5, (en, es)


def test_spanish_patterns_beat_english_patterns_on_spanish_text():
    assert (
        score_passage(ES, None, "es")["total_score"]
        > score_passage(ES, None, "en")["total_score"]
    )


def test_english_is_default():
    assert score_passage(EN) == score_passage(EN, None, "en")


def test_detect_lang():
    assert detect_lang("es-ES") == "es"
    assert detect_lang("en-US") == "en"
    assert detect_lang("fr") == "en"  # unsupported -> English patterns
    assert detect_lang(None, ES) == "es"
    assert detect_lang(None, EN) == "en"
