"""
src/transform/normalizer.py
===========================
Modul standarisasi atribut metadata publikasi ilmiah.
Menyeragamkan tipe dokumen (document_type) ke kosakata baku internal,
membersihkan format DOI dan URL, serta mengorkestrasi pembersihan dan NER pengarang.
"""

from typing import Dict, Any, Optional, List
import re

from src.transform.cleaner import DataCleaner
from src.transform.ner_author import AuthorNormalizer
from src.transform.keyword_enricher import KeywordEnricher
from src.load.schema import PublicationItem

# Kamus Pemetaan Tipe Dokumen Eksternal ke Kosakata Baku Internal
DOCUMENT_TYPE_MAPPING = {
    # Jurnal
    "journal-article": "jurnal",
    "journal_article": "jurnal",
    "journal-issue": "jurnal",
    "article": "jurnal",
    "journal": "jurnal",
    "jurnal": "jurnal",
    # Prosiding
    "proceedings-article": "prosiding",
    "conference-paper": "prosiding",
    "conference_paper": "prosiding",
    "proceedings": "prosiding",
    "conference": "prosiding",
    "prosiding": "prosiding",
    # Buku
    "book": "buku",
    "book-chapter": "buku",
    "book_chapter": "buku",
    "monograph": "buku",
    "edited-book": "buku",
    "buku": "buku",
    # Skripsi / Tesis / Disertasi
    "dissertation": "skripsi",
    "thesis": "skripsi",
    "master-thesis": "skripsi",
    "skripsi": "skripsi",
    "tugas-akhir": "skripsi"
}


def normalize_document_type(raw_type: Optional[str]) -> str:
    """
    Fungsi untuk mengubah tipe dokumen eksternal (contoh: 'journal-article', 'proceedings-article')
    menjadi kosakata baku internal ('jurnal', 'prosiding', 'buku', 'skripsi').

    :param raw_type: String tipe dokumen mentah dari API pangkalan data eksternal.
    :return: Kosakata baku internal (default: 'jurnal').
    """
    if not raw_type or not isinstance(raw_type, str):
        return "jurnal"

    cleaned_key = raw_type.lower().strip().replace(" ", "-")
    return DOCUMENT_TYPE_MAPPING.get(cleaned_key, "jurnal")


# Pemetaan kode bahasa ISO 639-1 / 639-2 ke nama bahasa Bahasa Indonesia
LANGUAGE_MAPPING: Dict[str, str] = {
    "id": "Indonesia",
    "ind": "Indonesia",
    "in": "Indonesia",
    "indonesia": "Indonesia",
    "indonesian": "Indonesia",
    "en": "Inggris",
    "eng": "Inggris",
    "english": "Inggris",
    "inggris": "Inggris",
    "ar": "Arab",
    "ara": "Arab",
    "arab": "Arab",
    "arabic": "Arab",
    "ms": "Melayu",
    "msa": "Melayu",
    "may": "Melayu",
    "malay": "Melayu",
    "melayu": "Melayu",
    "es": "Spanyol",
    "spa": "Spanyol",
    "spanish": "Spanyol",
    "fr": "Prancis",
    "fre": "Prancis",
    "fra": "Prancis",
    "french": "Prancis",
    "de": "Jerman",
    "ger": "Jerman",
    "deu": "Jerman",
    "german": "Jerman",
    "ja": "Jepang",
    "jpn": "Jepang",
    "japanese": "Jepang",
    "zh": "Mandarin",
    "chi": "Mandarin",
    "zho": "Mandarin",
    "chinese": "Mandarin",
    "nl": "Belanda",
    "dut": "Belanda",
    "nld": "Belanda",
    "dutch": "Belanda",
    "jv": "Jawa",
    "jw": "Jawa",
    "jav": "Jawa",
    "mad": "Madura",
}


def normalize_language(raw_lang: Optional[str]) -> Optional[str]:
    """
    Menormalisasi kode bahasa ISO (misal: 'id', 'en', 'ar', 'en-US') ke label Bahasa Indonesia.
    Mengembalikan None jika data bahasa kosong atau tidak tersedia.
    """
    if not raw_lang or not isinstance(raw_lang, str):
        return None
    cleaned = raw_lang.strip().lower()
    if not cleaned:
        return None
    # Tangani kode regional seperti 'en-us' atau 'id_ID'
    base_code = re.split(r"[-_]", cleaned)[0]
    if cleaned in LANGUAGE_MAPPING:
        return LANGUAGE_MAPPING[cleaned]
    if base_code in LANGUAGE_MAPPING:
        return LANGUAGE_MAPPING[base_code]
    return raw_lang.strip().title()


def normalize_physical_description(
    first_page: Optional[Any],
    last_page: Optional[Any]
) -> Optional[str]:
    """
    Membentuk deskripsi fisik halaman dalam format 'hlm. {first}-{last}' jika
    first_page dan last_page berbeda, atau 'hlm. {first}' jika keduanya bernilai sama
    (termasuk string 'X-X' seperti '63-63' atau '05007-05007'). Mengembalikan None jika tidak lengkap.
    """
    f_str = str(first_page).strip() if first_page is not None else ""
    l_str = str(last_page).strip() if last_page is not None else ""

    # Tangani jika string halaman berbentuk "X-X" atau "X-Y" dikirim melalui first_page saja
    if f_str and f_str.lower() != "none" and (not l_str or l_str.lower() == "none"):
        if re.search(r"[-–—]", f_str):
            parts = re.split(r"[-–—]", f_str, maxsplit=1)
            if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                f_str, l_str = parts[0].strip(), parts[1].strip()

    if f_str and l_str and f_str.lower() != "none" and l_str.lower() != "none":
        if f_str == l_str:
            return f"hlm. {f_str}"
        return f"hlm. {f_str}-{l_str}"
    return None


# Aturan pemetaan bidang ilmu / fokus jurnal ke label Bahasa Indonesia
JOURNAL_FOCUS_RULES: List[tuple[str, List[str]]] = [
    ("Teknik Informatika", [
        "computer science", "informatics", "information system", "information technology",
        "software", "artificial intelligence", "machine learning", "deep learning",
        "natural language processing", "computational linguistics", "programming language",
        "data mining", "cybersecurity", "human-computer interaction", "computer vision",
        "computer network", "cloud computing", "internet of things", "informatika",
        "ilmu komputer", "sistem informasi", "rekayasa perangkat lunak"
    ]),
    ("Matematika", [
        "mathematics", "statistics", "probability", "algebra", "calculus", "geometry",
        "matematika", "statistika"
    ]),
    ("Agama", [
        "religion", "religious", "islamic", "islam", "theology", "sharia", "syariah",
        "fiqh", "tafsir", "hadith", "hadis", "quran", "pesantren", "dakwah", "agama",
        "usuluddin", "muamalah"
    ]),
    ("Hukum", [
        "law", "legal", "jurisprudence", "criminology", "constitutional",
        "hukum", "pidana", "perdata", "tata negara"
    ]),
    ("Ekonomi dan Bisnis", [
        "economics", "econometrics", "finance", "business", "management", "accounting",
        "marketing", "entrepreneurship", "tourism", "hospitality", "ekonomi", "bisnis",
        "manajemen", "akuntansi", "keuangan", "perbankan"
    ]),
    ("Pendidikan", [
        "education", "pedagogy", "teaching", "curriculum", "educational", "learning",
        "e-learning", "teacher", "pendidikan", "pembelajaran", "kurikulum", "keguruan"
    ]),
    ("Kesehatan", [
        "medicine", "health", "nursing", "pharmacy", "pharmacology", "public health",
        "dentistry", "midwifery", "clinical", "nutrition", "medical", "biomedical",
        "kesehatan", "kedokteran", "keperawatan", "farmasi", "kebidanan", "gizi"
    ]),
    ("Pertanian", [
        "agriculture", "agricultural", "agronomy", "forestry", "fisheries",
        "animal science", "veterinary", "crop", "soil", "food science", "horticulture",
        "pertanian", "agribisnis", "agroteknologi", "peternakan", "perikanan", "kehutanan"
    ]),
    ("Teknik", [
        "engineering", "electrical", "mechanical", "civil", "industrial", "architecture",
        "teknik sipil", "teknik elektro", "teknik mesin", "teknik industri", "arsitektur"
    ]),
    ("Sains Alam", [
        "physics", "chemistry", "biology", "biological", "environmental",
        "earth and planetary", "materials science", "biochemistry", "biotechnology",
        "fisika", "kimia", "biologi", "lingkungan"
    ]),
    ("Sosial dan Humaniora", [
        "social sciences", "sociology", "psychology", "linguistics", "language and linguistics",
        "literature", "communication", "political science", "history", "philosophy",
        "arts and humanities", "library", "librarianship", "gender studies",
        "sosial", "psikologi", "komunikasi", "sastra", "bahasa", "sosiologi", "perpustakaan"
    ]),
]


def normalize_journal_focus(candidates: Optional[List[str]]) -> Optional[str]:
    """
    Memetakan daftar kandidat bidang ilmu (OpenAlex primary_topic/concepts atau Crossref subject)
    ke label fokus keilmuan Bahasa Indonesia standar.
    Mengembalikan None jika tidak ada kandidat yang valid.
    """
    if not candidates:
        return None

    clean_candidates = [str(c).strip() for c in candidates if c and str(c).strip()]
    if not clean_candidates:
        return None

    # Evaluasi setiap kandidat berurutan berdasarkan prioritas spesifik -> umum
    for cand in clean_candidates:
        cand_lower = cand.lower()
        for label, keywords in JOURNAL_FOCUS_RULES:
            for kw in keywords:
                if re.search(rf"\b{re.escape(kw)}", cand_lower):
                    return label

    return None


class MetadataNormalizer:
    """
    Normalizer terpadu untuk metadata publikasi akademik.
    """

    def __init__(self):
        self.cleaner = DataCleaner()
        self.author_normalizer = AuthorNormalizer()

    def normalize_doi(self, raw_doi: Optional[str]) -> Optional[str]:
        """
        Membersihkan DOI dari prefix URL http(s)://doi.org/.
        """
        if not raw_doi:
            return None

        clean = raw_doi.strip()
        clean = re.sub(r"^https?://(dx\.)?doi\.org/", "", clean, flags=re.IGNORECASE)
        clean = clean.strip()
        return clean if clean else None

    def normalize_document_type(self, raw_type: Optional[str]) -> str:
        """
        Wrapper instance method untuk menyeragamkan tipe dokumen.
        """
        return normalize_document_type(raw_type)

    def normalize_keywords(self, raw_keywords: Optional[List[str]]) -> List[str]:
        """
        Membersihkan daftar kata kunci: strip spasi, hilangkan string kosong dan duplikat.
        """
        if not raw_keywords or not isinstance(raw_keywords, list):
            return []

        cleaned: List[str] = []
        seen = set()

        for kw in raw_keywords:
            if isinstance(kw, str):
                c_kw = self.cleaner.clean_text(kw)
                if c_kw and c_kw.lower() not in seen:
                    cleaned.append(c_kw)
                    seen.add(c_kw.lower())

        return cleaned

    def transform(self, raw_record: Dict[str, Any]) -> Optional[PublicationItem]:
        """
        Menjalankan alur lengkap transformasi cerdas:
        1. Pembersihan data & validasi field wajib (DataCleaner).
        2. Normalisasi NER pengarang (AuthorNormalizer: pemisahan gelar).
        3. Standarisasi DOI, URL, jenis dokumen, dan kata kunci.
        4. Validasi skema akhir menjadi PublicationItem (status: 'pending').
        """
        # 1. Bersihkan rekod awal
        cleaned_rec = self.cleaner.clean_record(raw_record)
        if not cleaned_rec:
            return None

        # 2. Normalisasi pengarang (ekstraksi nama murni)
        raw_authors = cleaned_rec.get("authors", [])
        pure_authors = self.author_normalizer.normalize_authors(raw_authors)

        # 3. Normalisasi field lainnya
        clean_doi = self.normalize_doi(cleaned_rec.get("doi"))
        clean_doc_type = normalize_document_type(cleaned_rec.get("document_type"))
        clean_keywords = self.normalize_keywords(cleaned_rec.get("keywords", []))

        # Pengayaan kata kunci jika kosong
        if not clean_keywords:
            clean_keywords = KeywordEnricher.enrich_if_missing(
                keywords=clean_keywords,
                abstract=cleaned_rec.get("abstract"),
                title=cleaned_rec["title"]
            )

        # Resolusi URL yang valid
        url = cleaned_rec.get("url")
        if not url:
            url = f"https://doi.org/{clean_doi}" if clean_doi else "https://uim.ac.id"

        # Normalisasi atribut katalogisasi tambahan (safe & optional)
        clean_language = normalize_language(cleaned_rec.get("language"))
        clean_phys_desc = cleaned_rec.get("physical_description") or normalize_physical_description(
            cleaned_rec.get("first_page"),
            cleaned_rec.get("last_page")
        )
        focus_candidates = list(cleaned_rec.get("_focus_candidates", []))
        if cleaned_rec.get("journal_focus"):
            focus_candidates.insert(0, str(cleaned_rec["journal_focus"]))
        focus_candidates.extend(clean_keywords)
        clean_journal_focus = cleaned_rec.get("journal_focus") or normalize_journal_focus(focus_candidates)

        clean_subjects = self.normalize_keywords(cleaned_rec.get("subjects", []))
        if not clean_subjects and clean_keywords:
            clean_subjects = list(clean_keywords)
        elif clean_subjects and not clean_keywords:
            clean_keywords = list(clean_subjects)

        # 4. Bangun objek PublicationItem yang tervalidasi
        try:
            item = PublicationItem(
                title=cleaned_rec["title"],
                authors=pure_authors,
                edition=cleaned_rec.get("edition"),
                journal_focus=clean_journal_focus,
                isbn=cleaned_rec.get("isbn"),
                publisher=cleaned_rec.get("publisher"),
                year=int(cleaned_rec["year"]) if cleaned_rec.get("year") is not None else None,
                publish_place=cleaned_rec.get("publish_place"),
                physical_description=clean_phys_desc,
                subjects=clean_subjects,
                language=clean_language,
                abstract=cleaned_rec.get("abstract"),
                doi=clean_doi,
                source=cleaned_rec.get("source", "Crossref"),
                url=url,
                document_type=clean_doc_type,
                affiliations=cleaned_rec.get("affiliations", []),
                keywords=clean_keywords,
                status="pending"
            )
            return item
        except Exception as exc:
            print(f"[Transform Error] Gagal memvalidasi rekod '{cleaned_rec.get('title')}': {exc}")
            return None


if __name__ == "__main__":
    test_cases = [
        "journal-article",
        "proceedings-article",
        "book-chapter",
        "conference-paper",
        "dissertation",
        "unknown-type"
    ]
    print("=" * 60)
    print("PENGUJIAN NORMALISASI TIPE DOKUMEN")
    print("=" * 60)
    for tc in test_cases:
        res = normalize_document_type(tc)
        print(f"'{tc:22}' -> '{res}'")
    print("=" * 60)
