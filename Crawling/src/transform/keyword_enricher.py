"""
src/transform/keyword_enricher.py
=================================
Modul Pengayaan Kata Kunci (Keyword Enrichment) berbasis NLP.
Mengekstrak 3-5 kata kunci representatif dari abstrak ketika metadata asli
tidak menyediakan atribut 'keywords'.
"""

from typing import List, Optional
import re
from collections import Counter


class KeywordEnricher:
    """
    Ekstraktor kata kunci berbasis statistik n-gram dan filtering leksikal stopwords
    dwibahasa (Bahasa Indonesia & Bahasa Inggris).
    """

    # Stopwords umum Indonesia & Inggris
    STOPWORDS = {
        # Bahasa Indonesia
        "dan", "yang", "di", "dari", "ke", "ini", "itu", "untuk", "pada", "dengan",
        "adalah", "sebagai", "dalam", "oleh", "atau", "tentang", "antara", "tersebut",
        "dapat", "penelitian", "studi", "hasil", "metode", "analisis", "pembahasan",
        "bertujuan", "menunjukkan", "digunakan", "secara", "karena", "bahwa", "juga",
        # Bahasa Inggris
        "and", "the", "in", "of", "to", "for", "with", "on", "as", "by", "this",
        "that", "from", "at", "an", "is", "are", "was", "were", "be", "been", "have",
        "has", "had", "study", "research", "results", "method", "paper", "used", "using",
        "analysis", "show", "shows", "based", "which", "between", "aims"
    }

    @classmethod
    def extract_keywords(
        cls,
        abstract: Optional[str],
        title: str,
        max_keywords: int = 4
    ) -> List[str]:
        """
        Mengekstrak kata kunci esensial dari abstrak atau judul.
        """
        text_source = f"{title}. {abstract or ''}".lower()

        # Ekstraksi kata-kata alfanumerik minimal 3 karakter
        words = re.findall(r"\b[a-zA-Z]{3,}\b", text_source)

        filtered_words = [
            w for w in words
            if w not in cls.STOPWORDS and not w.isdigit()
        ]

        if not filtered_words:
            return []

        # Hitung frekuensi kata
        word_counts = Counter(filtered_words)

        # Ambil kata paling dominan
        top_words = [word.title() for word, _ in word_counts.most_common(max_keywords)]
        return top_words

    @classmethod
    def enrich_if_missing(
        cls,
        keywords: List[str],
        abstract: Optional[str],
        title: str
    ) -> List[str]:
        """
        Melengkapi kata kunci hanya jika daftar kata kunci kosong.
        """
        if keywords and len(keywords) > 0:
            return keywords

        return cls.extract_keywords(abstract=abstract, title=title)

