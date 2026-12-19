"""
src/transform/cleaner.py
========================
Modul pembersihan data mentah (Data Cleansing).
Menghilangkan rekod tanpa atribut esensial (judul atau tahun) menggunakan pandas,
membersihkan tag HTML/XML, escape character anomali, dan normalisasi spasi.
"""

from typing import Dict, Any, Optional, List
import html
import re
import os
import pandas as pd


# Kamus perbaikan encoding rusak / mojibake
MOJIBAKE_MAP = {
    "â€“": "-",
    "â€”": "-",
    "â€˜": "'",
    "â€™": "'",
    "â€œ": '"',
    "â€\x9d": '"',
    "â€\x9c": '"',
    "â€ ": '"',
    "â€ ": '"',
    "â€¢": "•",
    "â€¦": "...",
    "RÂ²": "R²",
    "Â²": "²",
    "Â³": "³",
    "Â±": "±",
    "Â°": "°",
    "Âµ": "µ",
    "â‰¥": "≥",
    "â‰¤": "≤",
    "â‰": "≠",
    "â†’": "→",
    "Ã—": "×",
    "Ã©": "é",
    "Ã¨": "è",
    "Ã¡": "á",
    "Ã­": "í",
    "Ã³": "ó",
    "Ãº": "ú",
    "Ã±": "ñ",
    "Ã§": "ç",
    "Â©": "©",
    "Â®": "®",
    "Â": ""
}


# Frasa wajib untuk memvalidasi afinitas Universitas Islam Madura
UIM_STRICT_PHRASES = [
    "universitas islam madura",
    "islamic university of madura",
    "madura islamic university",
    "uim.ac.id"
]


def fix_mojibake(text: str) -> str:
    """
    Memperbaiki karakter encoding rusak (mojibake) seperti â€“ -> -, RÂ² -> R², dll.
    """
    if not text:
        return ""
    for bad, good in MOJIBAKE_MAP.items():
        if bad in text:
            text = text.replace(bad, good)
    return text


def clean_word_artifacts(text: str) -> str:
    """
    Membersihkan sisa kode CSS/HTML Microsoft Word:
    /* Style Definitions */, table.MsoNormalTable, Normal 0 false false false, mso-* style.
    """
    if not text:
        return ""
    # Blok <style> dan <xml>
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<xml[\s\S]*?</xml>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<!--\[if[\s\S]*?<!\[endif\]-->", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"/\*[\s\S]*?\*/", " ", text)
    text = re.sub(r"table\.Mso\w+[\s\S]*?\}", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"p\.Mso\w+[\s\S]*?\}", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"Normal\s+0\s+false\s+false\s+false[\w\s\-]*?(?:-->|\n|\r|$)", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"mso-[\w\-]+:[^;\"'<>]+;?", " ", text, flags=re.IGNORECASE)
    return text


def clean_stuck_abstract_labels(text: str) -> str:
    """
    Merapikan kata 'Abstract' atau 'Abstrak' yang menempel tanpa spasi
    di tengah teks abstrak dwibahasa (bilingual abstract).
    Contoh:
    - 'CONCEPTSAbstractThe' -> 'CONCEPTS. Abstract: The'
    - 'pesantren. AbstrakModal' -> 'pesantren. Abstrak: Modal'
    - 'baruAbstract:' -> 'baru. Abstract:'
    """
    if not text:
        return ""

    # 1. Pisahkan kata sebelumnya yang menempel dengan Abstract/Abstrak
    # contoh: 'CONCEPTSAbstract' -> 'CONCEPTS. Abstract', 'baruAbstract' -> 'baru. Abstract'
    text = re.sub(r"([a-zA-Z0-9,\)\]])(Abstract|Abstrak)", r"\1. \2", text)

    # 2. Pisahkan kata sesudahnya yang menempel dengan Abstract/Abstrak
    # contoh: 'AbstractThe' -> 'Abstract: The', 'AbstrakKemampuan' -> 'Abstrak: Kemampuan'
    text = re.sub(r"\b(Abstract|Abstrak)([A-Za-z])", r"\1: \2", text)

    # 3. Rapikan tanda baca ganda dan spasi
    text = re.sub(r"\.\s*\.\s*", ". ", text)
    text = re.sub(r":\s*:\s*", ": ", text)
    text = re.sub(r"\.\s*:\s*", ": ", text)
    return re.sub(r"\s+", " ", text).strip()


def deduplicate_repeated_text(text: str) -> str:
    """
    Mendeteksi dan memotong jika teks abstrak berulang persis dua kali.
    """
    if not text or len(text) < 20:
        return text
    text = text.strip()
    n = len(text)
    # Cek pembagian pas di sekitar tengah (+- 5 karakter toleransi spasi pemisah)
    for offset in range(-5, 6):
        mid = (n // 2) + offset
        if 0 < mid < n:
            part1 = text[:mid].strip()
            part2 = text[mid:].strip()
            if part1 and part1 == part2:
                return part1

    # Cek duplikasi kalimat/paragraf
    sentences = [s.strip() for s in text.split(". ") if s.strip()]
    if len(sentences) >= 2 and len(sentences) % 2 == 0:
        half_s = len(sentences) // 2
        if sentences[:half_s] == sentences[half_s:]:
            return ". ".join(sentences[:half_s]) + "."

    return text


def is_relevant_institution_record(record: Dict[str, Any], query: str = "Universitas Islam Madura") -> bool:
    """
    Filter Validasi Institusi / Afiliasi Dinamis:
    Memastikan rekod lolos apabila salah satu entri pada affiliations
    (atau teks judul, abstrak, publisher, atau URL) memuat frasa kata kunci
    query yang sedang dicari secara case-insensitive.

    :param record: Dictionary metadata rekod publikasi.
    :param query: Kata kunci query pencarian institusi/afiliasi (default: 'Universitas Islam Madura').
    :return: True jika rekod relevan dengan parameter query, False jika tidak.
    """
    if not record or not isinstance(record, dict):
        return False

    q_clean = (query or "").strip().lower()
    if not q_clean:
        return True

    # Jika kueri adalah UIM (default), sertakan variasi terjemahan resmi & domain
    if "universitas islam madura" in q_clean or q_clean == "uim":
        target_phrases = [
            "universitas islam madura",
            "islamic university of madura",
            "madura islamic university",
            "uim.ac.id"
        ]
    else:
        target_phrases = [q_clean]

    text_parts = [
        str(record.get("title") or ""),
        str(record.get("abstract") or ""),
        str(record.get("url") or ""),
        str(record.get("doi") or "")
    ]
    for aff in record.get("affiliations", []):
        text_parts.append(str(aff))

    # Ekstraksi metadata mentah jika ada
    raw = record.get("_raw_metadata") or {}
    for auth in raw.get("authorships", []):
        for inst in auth.get("institutions", []):
            text_parts.append(inst.get("display_name", ""))
        for aff_str in auth.get("raw_affiliation_strings", []):
            text_parts.append(aff_str)
    for auth in raw.get("author", []):
        for aff in auth.get("affiliation", []):
            text_parts.append(aff.get("name", ""))
    for inst in raw.get("institution", []):
        text_parts.append(inst.get("name", ""))
    if raw.get("publisher"):
        text_parts.append(raw.get("publisher"))

    combined = " ".join(text_parts).lower()
    return any(phrase in combined for phrase in target_phrases)


# Alias untuk kompatibilitas fungsi pemanggil sebelumnya
is_strict_uim_record = is_relevant_institution_record


def to_title_case_if_caps(text: Optional[str]) -> Optional[str]:
    """
    Jika sebuah teks seluruhnya atau mayoritas ditulis dengan huruf kapital (ALL CAPS)
    atau seluruhnya huruf kecil, ubah menjadi format Title Case yang rapi dan pertahankan
    akronim umum (UIM, AI, LLM, NLP, ETL).
    """
    if not text or not isinstance(text, str):
        return text
    alpha_chars = [c for c in text if c.isalpha()]
    if not alpha_chars:
        return text
    upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
    all_lower = all(c.islower() for c in alpha_chars)
    if upper_ratio >= 0.65 or all_lower:
        titled = text.title()
        # Pertahankan kapitalisasi akronim umum
        titled = re.sub(r"\bUim\b", "UIM", titled)
        titled = re.sub(r"\bAi\b", "AI", titled)
        titled = re.sub(r"\bLlm\b", "LLM", titled)
        titled = re.sub(r"\bNlp\b", "NLP", titled)
        titled = re.sub(r"\bEtl\b", "ETL", titled)
        return titled
    return text


def clean_abstract_text(abstract: Optional[str]) -> Optional[str]:
    """
    Membersihkan teks abstrak:
    - Memperbaiki karakter encoding rusak / mojibake (â€“ -> -, RÂ² -> R², dll.)
    - Membersihkan kode CSS/HTML Microsoft Word (/* Style Definitions */, table.MsoNormalTable, Normal 0 false...)
    - Mengganti karakter literal \\n dan \\t (serta newline/tab fisik) menjadi spasi tunggal
    - Menghilangkan awalan 'Abstract:' atau 'ABSTRAK'
    - Mendeteksi dan memotong jika teks abstrak berulang persis dua kali.
    """
    if not abstract:
        return None

    raw = str(abstract)
    # 1. Perbaiki encoding rusak / mojibake
    raw = fix_mojibake(raw)
    # 2. Bersihkan artefak Word CSS/HTML
    raw = clean_word_artifacts(raw)
    # 3. Decode HTML entities, konversi non-breaking space (\xa0), & buang tag HTML tersisa
    raw = html.unescape(raw).replace("\xa0", " ")
    raw = re.sub(r"<[^>]+>", " ", raw)
    # 4. Ganti literal \n, \r, \t dan newline/tab asli menjadi spasi tunggal
    raw = raw.replace("\\n", " ").replace("\\r", " ").replace("\\t", " ")
    raw = raw.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    # 5. Rapikan kata 'Abstract' atau 'Abstrak' yang menempel tanpa spasi di tengah teks abstrak dwibahasa
    raw = clean_stuck_abstract_labels(raw)
    # 6. Hapus awalan kata Abstract atau ABSTRAK
    raw = re.sub(
        r"^(?:abstract|abstrak)\s*[:\.\-–—]?\s*",
        "",
        raw.strip(),
        flags=re.IGNORECASE
    )
    # 6. Rapikan spasi ganda
    raw = re.sub(r"\s+", " ", raw).strip()
    # 7. Deteksi dan potong teks abstrak yang berulang persis dua kali
    raw = deduplicate_repeated_text(raw)

    return raw if raw else None


def clean_mandatory_fields(raw_data_path: str) -> pd.DataFrame:
    """
    Membaca file .jsonl hasil ekstraksi menggunakan pustaka pandas,
    membuang baris yang tidak memiliki judul (title) atau tahun terbit (year),
    membersihkan whitespace ekstra, dan mengembalikan DataFrame data yang sudah bersih.

    :param raw_data_path: Lokasi file .jsonl hasil pemanenan (harvester).
    :return: pandas.DataFrame berisi rekod yang telah dibersihkan.
    """
    if not os.path.exists(raw_data_path):
        raise FileNotFoundError(f"File raw data tidak ditemukan: {raw_data_path}")

    # 1. Membaca file .jsonl ke dalam pandas DataFrame
    df = pd.read_json(raw_data_path, lines=True)

    if df.empty:
        return df

    # 2. Eliminasi baris dengan atribut esensial yang kosong (null/None)
    df = df.dropna(subset=["title", "year"])

    # 3. Pembersihan whitespace dan karakter anomali pada kolom 'title', serta konversi ALL CAPS ke Title Case
    df["title"] = (
        df["title"]
        .astype(str)
        .apply(lambda t: to_title_case_if_caps(re.sub(r"<[^>]+>", "", html.unescape(t).replace("\xa0", " ")).strip()))
        .str.replace(r"\s+", " ", regex=True)
    )

    # Buang judul yang kosong atau placeholder
    df = df[df["title"] != ""]
    df = df[~df["title"].str.lower().str.startswith("untitled")]
    df = df[~df["title"].str.lower().isin(["no title", "n/a", "none", "null", "judul tidak tersedia"])]

    # 4. Validasi dan pembersihan kolom 'year' (harus berupa integer valid)
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df = df.dropna(subset=["year"])
    df["year"] = df["year"].astype(int)
    # Batasi rentang tahun yang logis
    df = df[(df["year"] >= 1900) & (df["year"] <= 2035)]

    # 5. Pembersihan whitespace dan awalan 'Abstract/ABSTRAK' pada abstrak jika tersedia
    if "abstract" in df.columns:
        df["abstract"] = df["abstract"].apply(clean_abstract_text)

    # 6. Filter agar minimal memiliki pengarang jika kolom 'authors' ada
    if "authors" in df.columns:
        df = df[df["authors"].apply(lambda a: isinstance(a, list) and len(a) > 0)]

    df = df.reset_index(drop=True)
    return df


class DataCleaner:
    """
    Pembersih data bibliografi berbasis objek untuk pemrosesan per-rekod dalam pipeline ETL.
    """

    HTML_TAG_REGEX = re.compile(r"<[^>]+>")
    WHITESPACE_REGEX = re.compile(r"\s+")

    @classmethod
    def clean_text(cls, text: Optional[str]) -> Optional[str]:
        """
        Membersihkan string teks dari tag HTML, entitas HTML (&amp; dll),
        dan merapikan spasi.
        """
        if not text:
            return None

        unescaped = html.unescape(text).replace("\xa0", " ")
        no_tags = cls.HTML_TAG_REGEX.sub(" ", unescaped)
        cleaned = cls.WHITESPACE_REGEX.sub(" ", no_tags).strip()
        return cleaned if cleaned else None

    @classmethod
    def is_valid_record(cls, record: Dict[str, Any]) -> bool:
        """
        Memeriksa apakah data memenuhi kriteria esensial:
        - Memiliki judul (title) yang valid dan tidak kosong.
        - Memiliki tahun (year) yang berupa angka integer masuk akal.
        - Memiliki minimal satu nama pengarang.
        """
        title = record.get("title")
        if not title or not isinstance(title, str) or not title.strip():
            return False

        t_clean = title.strip().lower()
        placeholder_exact = {
            "untitled publication",
            "untitled",
            "[untitled]",
            "untitled document",
            "no title",
            "judul tidak tersedia",
            "n/a",
            "none",
            "null"
        }
        if t_clean in placeholder_exact or t_clean.startswith("untitled"):
            return False

        year = record.get("year")
        if year is None:
            return False
        try:
            year_int = int(year)
            if year_int < 1900 or year_int > 2035:
                return False
        except (ValueError, TypeError):
            return False

        authors = record.get("authors")
        if not authors or not isinstance(authors, list) or len(authors) == 0:
            return False

        return True

    @classmethod
    def clean_record(cls, record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Membersihkan seluruh field teks dalam rekod publikasi.
        Mengembalikan None jika rekod tidak valid / rusak.
        """
        if not cls.is_valid_record(record):
            return None

        cleaned_title = cls.clean_text(record.get("title"))
        if not cleaned_title:
            return None
        cleaned_title = to_title_case_if_caps(cleaned_title)

        cleaned_abstract = clean_abstract_text(record.get("abstract"))

        raw_authors = record.get("authors", [])
        cleaned_authors: List[str] = []
        for author in raw_authors:
            if isinstance(author, str):
                c_auth = cls.clean_text(author)
                if c_auth:
                    from src.transform.ner_author import deduplicate_name_tokens, is_institution_name
                    if is_institution_name(c_auth):
                        continue
                    c_auth = deduplicate_name_tokens(c_auth)
                    if not c_auth or c_auth == "Anonim" or is_institution_name(c_auth):
                        continue
                    cleaned_authors.append(c_auth)

        if not cleaned_authors:
            cleaned_authors = ["Anonim"]

        cleaned_record = dict(record)
        cleaned_record["title"] = cleaned_title
        cleaned_record["authors"] = cleaned_authors
        cleaned_record["abstract"] = cleaned_abstract

        return cleaned_record
