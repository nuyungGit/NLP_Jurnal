"""
src/transform/ner_author.py
===========================
Modul Named Entity Recognition (NER) dan Normalisasi Pengarang Indonesia.
Bertugas memisahkan nama murni pengarang dari gelar akademik hierarkis,
gelar keagamaan, serta afiliasi institusi yang tercampur menggunakan
kombinasi Regex Lexical Stripper dan model NLP spaCy.
"""

from typing import List, Tuple, Set, Optional
import re
import warnings

# Kamus Gelar Depan yang dinormalisasi (lowercase)
FRONT_TITLES: Set[str] = {
    # Akademik & Guru Besar
    "prof", "prof.", "professor",
    "dr", "dr.", "doktor",
    "eng", "eng.", "dr.eng", "dr.eng.",
    "ir", "ir.",
    "drs", "drs.",
    "dra", "dra.",
    # Profesi Medis / Keperawatan / Farmasi (Gelar Depan & Spesialis)
    "drg", "drg.", "dr", "dr.", "drh", "drh.",
    "apt", "apt.", "ns", "ns.", "bdn", "bdn.",
    "sp.tht-bkl", "sp.pd", "sp.a", "sp.b", "sp.og", "sp.jp", "sp.m", "sp.s",
    "sp.kk", "sp.an", "sp.rad", "sp.pk", "sp.ot", "sp.u", "sp.dv", "sp.gk",
    "sp.kj", "sp.bp-re", "sp.a(k)", "sp.a(k).",
    # Keagamaan
    "kh", "kh.", "k.h.", "kiai", "kyai",
    "h", "h.", "haji",
    "hj", "hj.", "hajjah",
    "ust", "ust.", "ustadz", "ustadzah",
    "tgk", "tgk.", "tengku",
    "habib", "sayyid",
    # Gelar Kebangsawanan Khusus
    "raden", "raden mas", "r.", "rd.", "mas", "tubagus", "tb.", "teuku"
}

# Kamus Gelar Belakang yang dinormalisasi (lowercase, tanpa titik)
BACK_TITLES: Set[str] = {
    # Doktoral / Internasional
    "phd", "ph.d", "ph.d.", "d.sc", "ed.d", "m.sc", "msc", "m.phil", "m.eng", "b.eng", "b.sc", "b.a", "m.a",
    "m.ed", "med", "m.cs", "mcs",
    # Magister Indonesia
    "m.kom", "mkom", "m.t", "mt", "m.si", "msi", "m.pd", "mpd", "m.pd.i", "mpdi", "m.e", "me", "m.h", "mh",
    "m.ag", "mag", "m.sos", "m.m", "mm", "m.kes", "m.farm", "m.p", "m.sn", "m.kep", "mkep",
    # Sarjana Indonesia
    "s.kom", "skom", "s.t", "st", "s.si", "ssi", "s.pd", "spd", "s.e", "se", "s.h", "sh",
    "s.ag", "sag", "s.sos", "s.ked", "s.farm", "s.psi", "s.sn", "s.stat", "s.kes", "s.p",
    "s.kep", "skep",
    # Gelar Vokasi Terapan (D4 / S2 Terapan / S3 Terapan)
    "s.tr.keb", "strkeb", "s.tr.kep", "strkep", "s.tr.kom", "strkom",
    "s.tr.t", "strt", "s.tr.ak", "strak", "s.tr.gz", "strgz",
    "s.tr.farm", "strfarm", "s.tr.kes", "strkes", "s.tr.sos", "s.tr.par",
    "m.tr.kom", "mtrkom", "m.tr.t", "mtrt", "m.tr.ak", "mtrak",
    "m.tr.keb", "mtrkeb", "m.tr.kep", "mtrkep", "m.tr.kes", "mtrkes",
    "dr.tr.kom", "dr.tr.t",
    # Profesi / Keagamaan / Spesialis
    "lc", "lc.", "sp.a", "sp.pd", "sp.b", "sp.og", "sp.a(k)", "sp.a(k).",
    "sp.tht-bkl", "sp.jp", "sp.m", "sp.s", "sp.kk", "sp.an", "sp.rad",
    "sp.pk", "sp.ot", "sp.u", "sp.dv", "sp.gk", "sp.kj", "sp.bp-re"
}

# Kata kunci nama institusi atau afiliasi akademik yang bukan nama orang
INSTITUTION_KEYWORDS: Set[str] = {
    "universitas", "university", "univ", "institut", "institute", "fakultas", "faculty",
    "politeknik", "polytechnic", "sekolah tinggi", "program studi", "prodi",
    "departemen", "department", "jurusan", "laboratorium", "pusat studi",
    "perpustakaan", "library", "lppm", "kopertis", "kopertais", "kemendikbud",
    "kemenag", "pemkab", "pemerintah kabupaten", "uim pamekasan", "center of", "centre of"
}


def is_institution_name(name: str) -> bool:
    """
    Memeriksa apakah sebuah string adalah nama institusi/afiliasi (bukan nama orang).
    Contoh: 'Universitas Islam Madura', 'Universitas Brawijaya', 'Fakultas Teknik'.
    """
    if not name or not isinstance(name, str):
        return False
    n_lower = name.lower()
    return any(k in n_lower for k in INSTITUTION_KEYWORDS)


def strip_nfn_prefix(name: str) -> str:
    """
    Menghapus prefiks 'Nfn ' (No First Name) atau variasinya di awal nama penulis.
    Contoh: 'Nfn Iswahyudi' -> 'Iswahyudi', 'Nfn. Sustiyana' -> 'Sustiyana'.
    """
    if not name or not isinstance(name, str):
        return ""
    cleaned = re.sub(
        r"^(?:nfn|n\.f\.n|nln|n\.l\.n|nmn|n\.m\.n)\.?\s*[,.\-–—]?\s*",
        "",
        name.strip(),
        flags=re.IGNORECASE
    )
    return cleaned.strip(" *†‡§#^.,-")


def _is_front_title(word: str) -> bool:
    w_lower = word.lower().strip()
    w_clean = w_lower.rstrip(".,")
    if (w_lower in FRONT_TITLES) or (w_clean in FRONT_TITLES) or (f"{w_clean}." in FRONT_TITLES):
        return True
    # Gelar profesi dokter umum, gigi, hewan (dr, dr., drg, drg., drh, drh.)
    if re.match(r"^dr[gh]?\.?$", w_lower):
        return True
    # Gelar profesi dokter spesialis (Sp.[A-Z-]+, e.g. Sp.THT-BKL, Sp.PD, Sp.A(K), Subsp.Onk)
    if re.match(r"^(?:sub)?sp\.[a-z0-9\-]+(?:\([a-z0-9\-]+\))?\.?$", w_lower):
        return True
    return False


def _is_back_title(phrase: str) -> bool:
    p_lower = phrase.lower().strip(" ,.")
    p_no_dots = p_lower.replace(".", "")
    if (p_lower in BACK_TITLES) or (p_no_dots in BACK_TITLES):
        return True
    # Pola gelar dokter spesialis jika ditaruh di belakang nama:
    # Contoh: 'dr. Puguh Setyo Nurgoroho, Sp.THT-BKL' atau tanpa koma
    if re.match(r"^(?:sub)?sp\.?[a-z0-9\-]+(?:\([a-z0-9\-]+\))?\.?$", p_lower):
        return True
    # Pola gelar vokasi terapan (S.Tr.*, M.Tr.*, Dr.Tr.*, mis. S.Tr.Keb., S.Tr.Kom., M.Tr.Kom.)
    if re.match(r"^(?:s|m|dr)\.tr\.[a-z0-9\-]+(?:\([a-z0-9\-]+\))?\.?$", p_lower):
        return True
    return False


def _sanitize_author_edge_cases(name: str) -> str:
    """
    Sanitasi edge case nama penulis tanpa merusak tanda hubung marga (mis. Taroeno-Hariadi):
    1. Hapus karakter angka superskrip Unicode (¹²³⁴⁵⁶⁷⁸⁹⁰).
    2. Hapus awalan NIM mahasiswa di depan nama (mis. 'NIM.: 20101040030 ').
    3. Hapus tanda hubung nyasar yang diapit spasi di tengah nama ('Widia - Setiawan' -> 'Widia Setiawan').
    """
    if not name or not isinstance(name, str):
        return ""
    cleaned = re.sub(r"[\u00B2\u00B3\u00B9\u2070-\u2079]+", "", name)
    cleaned = re.sub(r"^\s*NIM\.?\s*:?\s*\d+\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+-\s+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def deduplicate_name_tokens(name: str) -> str:
    """
    Normalisasi Nama Kembar di Author NER:
    - Menghapus pengulangan kata identik pada nama penulis
      (misalnya 'Hozairi Hozairi' -> 'Hozairi', 'Iqbal Iqbal Iqbal' -> 'Iqbal', 'Hartini Hartini' -> 'Hartini').
    - Mengubah nama yang seluruhnya huruf kecil (misalnya 'moh aminollah hamzah') atau
      mayoritas huruf besar menjadi format Title Case yang rapi.
    """
    if not name or not isinstance(name, str):
        return "Anonim"

    clean = _sanitize_author_edge_cases(str(name))
    clean = re.sub(r"[\*\†\‡\§\#\^]+", "", clean).strip(" *†‡§#^.,-")
    words = clean.split()
    if not words:
        return "Anonim"

    # 1. Seluruh kata dalam nama identik persis (misal 'Iqbal Iqbal Iqbal' -> 'Iqbal')
    if all(w.lower() == words[0].lower() for w in words):
        words = [words[0]]
    else:
        # 2. Separuh pertama nama mengulang separuh kedua (misal 'Hozairi Hozairi' atau 'Moh Amin Moh Amin')
        if len(words) >= 2 and len(words) % 2 == 0:
            k = len(words) // 2
            if [w.lower() for w in words[:k]] == [w.lower() for w in words[k:]]:
                words = words[:k]
        # 3. Kata berulang yang berdampingan (misal 'Ach. Hozairi Hozairi' -> 'Ach. Hozairi')
        deduped = []
        for w in words:
            if not deduped or w.lower() != deduped[-1].lower():
                deduped.append(w)
        words = deduped

    res = " ".join(words).strip(" *†‡§#^.,-")
    alpha_chars = [c for c in res if c.isalpha()]
    if alpha_chars:
        # Jika seluruhnya huruf kecil atau mayoritas huruf besar, ubah menjadi Title Case
        if all(c.islower() for c in alpha_chars) or (sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars) >= 0.65):
            res = res.title()

    return res if res else "Anonim"


def extract_name_and_titles(name: str) -> Tuple[str, List[str]]:
    """
    Memisahkan nama murni dari gelar akademik dan mengembalikan tuple:
    (pure_name, detected_titles)
    """
    if not name or not isinstance(name, str):
        return "Anonim", []

    # 1. Hapus prefiks 'Nfn ' (No First Name) jika ada & sanitasi edge cases
    clean = strip_nfn_prefix(name)
    clean = _sanitize_author_edge_cases(clean)

    # 2. Bersihkan simbol non-nama seperti *, †, ‡, §, #, ^
    clean = re.sub(r"[\*\†\‡\§\#\^]+", "", str(clean)).strip(" *†‡§#^.,-")

    # 2b. Rapikan spasi pada gelar spesialis medis seperti 'Sp. THT-BKL' -> 'Sp.THT-BKL'
    clean = re.sub(r"\b((?:sub)?sp\.)\s+([a-zA-Z0-9\-]+)", r"\1\2", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b((?:sub)?sp\.[a-zA-Z0-9\-]+)\s*(\([a-zA-Z0-9\-]+\))", r"\1\2", clean, flags=re.IGNORECASE)

    # 3. Bersihkan tanda kurung afiliasi / email / departemen
    clean = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", "", clean).strip()
    clean = re.sub(
        r"[, ]+(?:Departemen|Department|Fakultas|Faculty|Universitas|University|Prodi|Program Studi|Politeknik|Institut)[\w\s.,]*$",
        "",
        clean,
        flags=re.IGNORECASE
    ).strip()

    # 4. Jika setelah dibersihkan sisa teks merupakan nama institusi murni, buang
    if not clean or is_institution_name(clean):
        return "", []

    detected_titles: List[str] = []

    # 5. Pisahkan bagian utama dengan gelar belakang setelah koma
    parts = [p.strip() for p in clean.split(",") if p.strip()]
    if not parts:
        return "Anonim", []

    main_part = parts[0]
    extra_parts = parts[1:]

    valid_name_parts = []
    for p in extra_parts:
        if _is_back_title(p):
            detected_titles.append(p)
        else:
            valid_name_parts.append(p)

    # 4. Strip gelar depan dari main_part secara berurutan
    words = main_part.split()
    start_idx = 0
    while start_idx < len(words):
        word = words[start_idx]
        if _is_front_title(word):
            detected_titles.append(word)
            start_idx += 1
        else:
            break

    pure_words = words[start_idx:]

    # 5. Periksa apakah kata terakhir dalam main_part adalah gelar belakang tanpa koma
    while pure_words and len(pure_words) > 1:
        last_word = pure_words[-1]
        if _is_back_title(last_word):
            detected_titles.append(last_word)
            pure_words = pure_words[:-1]
        else:
            break

    final_tokens = pure_words + valid_name_parts
    raw_name = " ".join(final_tokens).strip(" *†‡§#^.,-")
    pure_name = deduplicate_name_tokens(raw_name)
    if is_institution_name(pure_name):
        return "", []

    return (pure_name if pure_name else "Anonim"), detected_titles


def strip_academic_titles(name: str) -> str:
    """
    Fungsi berbasis Regex dan Tokenizer untuk menghapus kamus/pola gelar
    akademik Indonesia (seperti Prof., Dr., Ir., S.Kom., M.T., M.Pd., K.H., Hj.)
    serta teks afiliasi, simbol non-nama, nama kembar berulang, dan nama institusi.

    :param name: String nama mentah lengkap dengan gelar (misal: 'Prof. Dr. Andi Wijaya, S.Kom., M.T.')
    :return: String nama murni pengarang (misal: 'Andi Wijaya')
    """
    name = strip_nfn_prefix(name)
    pure_name, _ = extract_name_and_titles(name)
    if not pure_name or pure_name == "Anonim" or is_institution_name(pure_name):
        return ""
    pure_name = deduplicate_name_tokens(pure_name)
    if is_institution_name(pure_name):
        return ""
    return pure_name if pure_name else "Anonim"


class AuthorNERNormalizer:
    """
    Kelas normalisasi pengarang berbasis spaCy NLP dan Regex Stripper.
    Mendeteksi entitas PERSON dari teks gabungan atau ambigu, kemudian
    membersihkan gelar akademik untuk menghasilkan daftar nama pengarang murni.
    """

    def __init__(self, spacy_model: str = "en_core_web_sm"):
        self.nlp = None
        self._load_spacy(spacy_model)

    def _load_spacy(self, model_name: str) -> None:
        """
        Memuat model spaCy dengan fallback yang aman.
        """
        try:
            import spacy
            try:
                self.nlp = spacy.load(model_name)
            except OSError:
                # Jika model belum terunduh, buat blank model atau coba model default
                try:
                    self.nlp = spacy.blank("en")
                except Exception:
                    self.nlp = None
        except ImportError:
            warnings.warn("Pustaka spaCy belum terpasang. Menggunakan fallback Regex NER.")
            self.nlp = None

    def clean_single_author(self, raw_name: str) -> Tuple[str, List[str]]:
        """
        Membersihkan satu nama pengarang dan mengembalikan tuple (nama_murni, list_gelar).
        """
        return extract_name_and_titles(raw_name)

    def extract_person_names(self, text: str) -> List[str]:
        """
        Mendeteksi entitas nama pengarang (PERSON) dari teks string input
        (misal: 'Prof. Dr. Andi Wijaya, S.Kom., M.T. dan Ir. Budi Susilo').

        Mengembalikan list nama murni: ['Andi Wijaya', 'Budi Susilo'].
        """
        if not text or not isinstance(text, str):
            return ["Anonim"]

        # 1. Pisahkan teks berdasarkan kata hubung / konjungsi penulis
        # Pola konjungsi: ' dan ', ' and ', ';', '&'
        sub_texts = re.split(r"\s+dan\s+|\s+and\s+|;|\s+&\s+", text, flags=re.IGNORECASE)

        cleaned_names: List[str] = []

        for sub in sub_texts:
            sub = sub.strip()
            if not sub or is_institution_name(sub):
                continue

            # Bersihkan gelar akademik terlebih dahulu
            pure_candidate = strip_academic_titles(sub)
            if not pure_candidate or is_institution_name(pure_candidate):
                continue

            # Jika spaCy dengan komponen NER tersedia, verifikasi entitas nama
            if self.nlp and hasattr(self.nlp, "pipe_names") and "ner" in self.nlp.pipe_names:
                doc = self.nlp(pure_candidate)
                person_ents = [ent.text.strip() for ent in doc.ents if ent.label_ == "PERSON"]
                if person_ents:
                    for p in person_ents:
                        if p and p not in cleaned_names and p != "Anonim":
                            cleaned_names.append(p)
                    continue

            # Fallback ke hasil pembersihan murni
            if pure_candidate and pure_candidate != "Anonim" and pure_candidate not in cleaned_names:
                cleaned_names.append(pure_candidate)

        return cleaned_names if cleaned_names else ["Anonim"]

    def normalize_authors(self, authors: List[str]) -> List[str]:
        """
        Menerima list nama/string pengarang dan mengembalikan list nama murni.
        """
        all_pure_names: List[str] = []
        for author_entry in authors:
            extracted = self.extract_person_names(author_entry)
            for name in extracted:
                if name not in all_pure_names:
                    all_pure_names.append(name)
        return all_pure_names if all_pure_names else ["Anonim"]


# Alias untuk kompatibilitas pipeline yang sudah ada
AuthorNormalizer = AuthorNERNormalizer


if __name__ == "__main__":
    normalizer = AuthorNERNormalizer()

    # Uji Coba String Contoh Sesuai Spesifikasi:
    sample_text = "Prof. Dr. Andi Wijaya, S.Kom., M.T. dan Ir. Budi Susilo"
    print("=" * 60)
    print("PENGUJIAN AUTHOR NER & ACADEMIC TITLE STRIPPER")
    print("=" * 60)
    print(f"Input Teks : '{sample_text}'")

    result = normalizer.extract_person_names(sample_text)
    print(f"Output List: {result}")
    print("=" * 60)

    # Verifikasi assert
    assert result == ["Andi Wijaya", "Budi Susilo"], f"Hasil tidak cocok: {result}"
    print("STATUS: PENGUJIAN BERHASIL (100% COCOK)!\n")
