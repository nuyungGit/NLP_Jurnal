"""
tests/test_transform.py
======================
Pengujian unit untuk modul transformasi data (Fase 2: Transform):
- DataCleaner: pembersihan tag HTML dan validasi field wajib
- AuthorNormalizer: ekstraksi nama murni pengarang dan pemisahan gelar Indonesia
- MetadataNormalizer: transformasi menyeluruh ke PublicationItem
- SemanticDeduplicator: deduplikasi eksak DOI dan fuzzy string matching judul
- KeywordEnricher: ekstraksi kata kunci otomatis dari abstrak
"""

import pytest
from src.transform.cleaner import DataCleaner, clean_mandatory_fields
from src.transform.ner_author import AuthorNormalizer, strip_academic_titles, AuthorNERNormalizer
from src.transform.normalizer import MetadataNormalizer
from src.transform.deduplicator import SemanticDeduplicator
from src.transform.keyword_enricher import KeywordEnricher
from src.load.schema import PublicationItem


def test_clean_mandatory_fields_pandas():
    """
    Menguji fungsi clean_mandatory_fields menggunakan pandas pada file jsonl.
    """
    import os
    raw_path = os.path.join("storage", "raw", "2026-11-10_openalex.jsonl")
    if os.path.exists(raw_path):
        df = clean_mandatory_fields(raw_path)
        assert not df.empty
        assert "title" in df.columns
        assert "year" in df.columns
        assert df["title"].isnull().sum() == 0
        assert df["year"].isnull().sum() == 0


def test_strip_academic_titles_function():
    """
    Menguji fungsi strip_academic_titles berbasis regex.
    """
    sample = "Prof. Dr. Andi Wijaya, S.Kom., M.T."
    assert strip_academic_titles(sample) == "Andi Wijaya"


def test_author_ner_normalizer_person_extraction():
    """
    Menguji AuthorNERNormalizer pada teks konjungsi pengarang.
    """
    normalizer = AuthorNERNormalizer()
    text = "Prof. Dr. Andi Wijaya, S.Kom., M.T. dan Ir. Budi Susilo"
    names = normalizer.extract_person_names(text)
    assert names == ["Andi Wijaya", "Budi Susilo"]


def test_cleaner_strips_html_and_entities():
    """
    Menguji bahwa cleaner membersihkan tag HTML, XML JATS, dan karakter entitas.
    """
    raw_title = "New <i>Sesquiterpenes</i> from &amp; Coral &quot;Nephthea&quot; <jats:p></jats:p>"
    cleaned = DataCleaner.clean_text(raw_title)
    assert cleaned == 'New Sesquiterpenes from & Coral "Nephthea"'


def test_cleaner_detects_invalid_record():
    """
    Menguji deteksi rekod rusak (tanpa judul atau tanpa tahun).
    """
    # Tanpa judul
    rec_no_title = {"title": "   ", "year": 2026, "authors": ["Ahmad"]}
    assert DataCleaner.is_valid_record(rec_no_title) is False

    # Tanpa tahun
    rec_no_year = {"title": "Judul Valid", "year": None, "authors": ["Ahmad"]}
    assert DataCleaner.is_valid_record(rec_no_year) is False

    # Tanpa pengarang
    rec_no_authors = {"title": "Judul Valid", "year": 2026, "authors": []}
    assert DataCleaner.is_valid_record(rec_no_authors) is False


def test_author_normalizer_hierarchical_titles():
    """
    Menguji ekstraksi nama murni dari rentetan gelar akademik hierarkis Indonesia.
    """
    normalizer = AuthorNormalizer()

    # Gelar Depan & Belakang Berlapis
    raw_1 = "Prof. Dr. Ir. H. Ahmad Fauzi, M.Kom., Ph.D."
    clean_1, titles_1 = normalizer.clean_single_author(raw_1)
    assert clean_1 == "Ahmad Fauzi"
    assert "prof" in [t.lower().rstrip(".") for t in titles_1]

    # Sarjana & Magister Teknik
    raw_2 = "Budi Susilo, S.T., M.T."
    clean_2, _ = normalizer.clean_single_author(raw_2)
    assert clean_2 == "Budi Susilo"

    # Gelar Keagamaan & Pendidikan
    raw_3 = "Hj. Siti Aminah, M.Pd."
    clean_3, _ = normalizer.clean_single_author(raw_3)
    assert clean_3 == "Siti Aminah"

    # Gelar Kiai / Pesantren
    raw_4 = "K.H. Syamsul Arifin"
    clean_4, _ = normalizer.clean_single_author(raw_4)
    assert clean_4 == "Syamsul Arifin"


def test_author_normalizer_removes_affiliation_leakage():
    """
    Menguji bahwa teks afiliasi kampus dalam tanda kurung berhasil dihilangkan dari nama.
    """
    normalizer = AuthorNormalizer()
    raw = "Dr. Mohammad Ali (Universitas Islam Madura)"
    clean, _ = normalizer.clean_single_author(raw)
    assert clean == "Mohammad Ali"


def test_metadata_normalizer_end_to_end():
    """
    Menguji transformasi end-to-end dari kamus data mentah ke objek PublicationItem.
    """
    normalizer = MetadataNormalizer()
    raw_input = {
        "title": "Penerapan <i>Machine Learning</i> pada Jaringan Sensor",
        "authors": ["Prof. Dr. Andi Wijaya, M.T.", "Dra. Nurul Hidayah, M.Si."],
        "year": "2026",
        "abstract": "<jats:p>Abstrak penelitian ini membahas algoritma klasifikasi...</jats:p>",
        "doi": "https://doi.org/10.1234/js.2026.01",
        "source": "Crossref",
        "url": "https://doi.org/10.1234/js.2026.01",
        "document_type": "journal-article",
        "keywords": ["Machine Learning", "Sensor", ""]
    }

    item = normalizer.transform(raw_input)
    assert item is not None
    assert item.title == "Penerapan Machine Learning pada Jaringan Sensor"
    assert item.authors == ["Andi Wijaya", "Nurul Hidayah"]
    assert item.year == 2026
    assert item.doi == "10.1234/js.2026.01"
    assert item.document_type == "jurnal"
    assert item.status == "pending"
    assert item.keywords == ["Machine Learning", "Sensor"]


def test_deduplicator_exact_doi():
    """
    Menguji eliminasi duplikat pada tingkat 1 (Exact DOI Match).
    """
    dedup = SemanticDeduplicator()

    item1 = PublicationItem(
        title="Pengembangan Aplikasi Mobile",
        authors=["Faisal"],
        year=2026,
        doi="10.1111/mobile.2026",
        source="Crossref",
        url="https://doi.org/10.1111/mobile.2026",
        status="pending"
    )

    item2_dup = PublicationItem(
        title="Pengembangan Aplikasi Mobile Versi Lain",
        authors=["Faisal A."],
        year=2026,
        doi="10.1111/mobile.2026",  # DOI Sama
        source="OpenAlex",
        url="https://openalex.org/W999",
        status="pending"
    )

    result = dedup.deduplicate([item1, item2_dup])
    assert len(result) == 1
    assert result[0].source == "Crossref"


def test_deduplicator_fuzzy_title_matching():
    """
    Menguji eliminasi duplikat pada tingkat 2 (Fuzzy Title Matching >= 88%).
    """
    dedup = SemanticDeduplicator(fuzzy_threshold=88)

    item1 = PublicationItem(
        title="Analisis Kinerja Jaringan Syaraf Tiruan pada Citra Medis",
        authors=["Budi Santoso"],
        year=2026,
        doi="10.2222/jst.01",
        source="Crossref",
        url="https://doi.org/10.2222/jst.01",
        status="pending"
    )

    # Judul dengan variasi spasi / huruf kecil / tanda hubung tanpa DOI
    item2_dup = PublicationItem(
        title="Analisis Kinerja Jaringan Syaraf Tiruan Pada Citra Medis.",
        authors=["Budi S."],
        year=2026,
        doi=None,
        source="DOAJ",
        url="https://doaj.org/article/555",
        status="pending"
    )

    result = dedup.deduplicate([item1, item2_dup])
    assert len(result) == 1


def test_keyword_enricher_extracts_from_abstract():
    """
    Menguji pengayaan kata kunci otomatis saat atribut kata kunci kosong.
    """
    title = "Sistem Pendukung Keputusan Pemilihan Dosen Berprestasi"
    abstract = "Penelitian ini mengembangkan sistem pendukung keputusan menggunakan metode analytical hierarchy process untuk evaluasi kinerja akademik universitas."

    keywords = KeywordEnricher.enrich_if_missing(
        keywords=[],
        abstract=abstract,
        title=title
    )

    assert len(keywords) > 0
    # Kata kunci tidak boleh mengandung stopwords
    assert "dan" not in [k.lower() for k in keywords]
    assert "ini" not in [k.lower() for k in keywords]


def test_cleaner_rejects_placeholder_titles():
    """
    Menguji bahwa cleaner menolak judul kosong atau placeholder seperti 'Untitled Publication'.
    """
    rec_untitled_1 = {"title": "Untitled Publication", "year": 2026, "authors": ["Ahmad"]}
    rec_untitled_2 = {"title": "untitled", "year": 2026, "authors": ["Ahmad"]}
    rec_no_title = {"title": "No Title", "year": 2026, "authors": ["Ahmad"]}

    assert DataCleaner.is_valid_record(rec_untitled_1) is False
    assert DataCleaner.is_valid_record(rec_untitled_2) is False
    assert DataCleaner.is_valid_record(rec_no_title) is False


def test_author_ner_token_deduplication():
    """
    Menguji penghapusan kata kembar pada nama pengarang dan normalisasi huruf kecil ke Title Case.
    """
    from src.transform.ner_author import deduplicate_name_tokens

    assert strip_academic_titles("Hozairi Hozairi") == "Hozairi"
    assert strip_academic_titles("Iqbal Iqbal Iqbal") == "Iqbal"
    assert strip_academic_titles("Hartini Hartini") == "Hartini"
    assert strip_academic_titles("moh aminollah hamzah") == "Moh Aminollah Hamzah"
    assert deduplicate_name_tokens("ACH. HOZAIRI HOZAIRI") == "Ach. Hozairi"


def test_abstract_sanitation_word_mojibake_dedup():
    """
    Menguji sanitasi kode Word CSS, perbaikan mojibake, karakter literal \\n\\t, dan deteksi teks kembar.
    """
    from src.transform.cleaner import clean_abstract_text

    dirty_sample = (
        '<style>/* Style Definitions */ table.MsoNormalTable {mso-style-name:"Table Normal";}</style>\n'
        'Normal 0 false false false EN-US X-NONE AR-SA\n'
        'Abstract: Hasil analisis menunjukkan nilai RÂ² = 0.85â€“0.90.\\n\\tPenelitian dilakukan di UIM. '
        'Hasil analisis menunjukkan nilai RÂ² = 0.85â€“0.90.\\n\\tPenelitian dilakukan di UIM.'
    )
    cleaned = clean_abstract_text(dirty_sample)
    assert "MsoNormalTable" not in cleaned
    assert "Normal 0 false" not in cleaned
    assert "Abstract:" not in cleaned
    assert "R²" in cleaned
    assert "0.85-0.90" in cleaned
    assert "\\n" not in cleaned
    assert "\\t" not in cleaned
    # Memastikan tidak terduplikasi dua kali
    assert cleaned.count("Penelitian dilakukan di UIM") == 1


def test_strict_uim_filter():
    """
    Menguji filter ketat afiliasi UIM untuk meloloskan kampus UIM dan membuang kampus lain.
    """
    from src.transform.cleaner import is_strict_uim_record

    uim_rec = {
        "title": "Analisis Sistem Informasi",
        "abstract": "Studi kasus di Universitas Islam Madura",
        "url": "http://uim.ac.id/journal/1",
        "authors": ["Hozairi"]
    }
    non_uim_rec = {
        "title": "Pemberdayaan Garam Madura",
        "abstract": "Penelitian di Universitas Trunojoyo Madura (UTM)",
        "url": "http://journal.trunojoyo.ac.id/1",
        "authors": ["Budi Santoso"]
    }
    unira_rec = {
        "title": "Hukum Ekonomi Syariah",
        "abstract": "Studi di Universitas Madura (UNIRA)",
        "url": "http://unira.ac.id/journal/1",
        "authors": ["Ahmad"]
    }

    assert is_strict_uim_record(uim_rec) is True
    assert is_strict_uim_record(non_uim_rec) is False
    assert is_strict_uim_record(unira_rec) is False


def test_filter_institution_names_from_authors():
    """
    Menguji bahwa nama institusi/universitas dibuang dari daftar authors.
    """
    from src.transform.ner_author import is_institution_name, strip_academic_titles

    assert is_institution_name("Universitas Islam Madura") is True
    assert is_institution_name("Universitas Brawijaya") is True
    assert is_institution_name("Fakultas Teknik") is True
    assert is_institution_name("Hozairi") is False

    assert strip_academic_titles("Universitas Islam Madura") == ""
    assert strip_academic_titles("Universitas Brawijaya") == ""


def test_strip_nfn_prefix():
    """
    Menguji penghapusan prefiks 'Nfn ' pada nama pengarang.
    """
    from src.transform.ner_author import strip_academic_titles, strip_nfn_prefix

    assert strip_nfn_prefix("Nfn Iswahyudi") == "Iswahyudi"
    assert strip_nfn_prefix("Nfn. Sustiyana") == "Sustiyana"
    assert strip_nfn_prefix("NFN Hozairi") == "Hozairi"
    assert strip_academic_titles("Nfn Iswahyudi") == "Iswahyudi"


def test_clean_stuck_abstract_labels():
    """
    Menguji perapian kata 'Abstract' atau 'Abstrak' yang menempel tanpa spasi di tengah abstrak dwibahasa.
    """
    from src.transform.cleaner import clean_stuck_abstract_labels

    raw1 = "UNDERSTANDING OF CONCEPTSAbstractThe ability to think creative."
    cleaned1 = clean_stuck_abstract_labels(raw1)
    assert "CONCEPTS. Abstract: The" in cleaned1

    raw2 = "Modal sosial santri. AbstrakModal besar yang dimiliki pesantren."
    cleaned2 = clean_stuck_abstract_labels(raw2)
    assert "Abstrak: Modal" in cleaned2


def test_dynamic_institution_filter():
    """
    Menguji bahwa filter validasi institusi dinamis mengikuti parameter query pengguna (case-insensitive).
    """
    from src.transform.cleaner import is_relevant_institution_record

    rec_ub = {
        "title": "Analisis Sistem Informasi Manajemen",
        "abstract": "Studi kasus di Universitas Brawijaya",
        "url": "http://ub.ac.id/journal/1",
        "affiliations": ["Universitas Brawijaya"],
        "authors": ["Ahmad"]
    }
    rec_its = {
        "title": "Optimasi Jaringan Komputer",
        "abstract": "Studi di Institut Teknologi Sepuluh Nopember",
        "url": "http://its.ac.id/journal/2",
        "affiliations": ["Institut Teknologi Sepuluh Nopember"],
        "authors": ["Budi"]
    }

    # Kueri Universitas Brawijaya (case-insensitive)
    assert is_relevant_institution_record(rec_ub, query="universitas brawijaya") is True
    assert is_relevant_institution_record(rec_ub, query="UNIVERSITAS BRAWIJAYA") is True
    assert is_relevant_institution_record(rec_its, query="Universitas Brawijaya") is False

    # Kueri Institut Teknologi Sepuluh Nopember (case-insensitive)
    assert is_relevant_institution_record(rec_its, query="institut teknologi sepuluh nopember") is True
    assert is_relevant_institution_record(rec_ub, query="Institut Teknologi Sepuluh Nopember") is False


def test_medical_and_specialist_titles():
    """
    Menguji pembersihan gelar medis umum (dr., drg., drh.) dan spesialis (Sp.THT-BKL, Sp.PD, Sp.[A-Z-]+).
    """
    from src.transform.ner_author import strip_academic_titles

    assert strip_academic_titles("Sp.THT-BKL dr. Puguh Setyo Nurgoroho") == "Puguh Setyo Nurgoroho"
    assert strip_academic_titles("dr. Puguh Setyo Nurgoroho, Sp.THT-BKL") == "Puguh Setyo Nurgoroho"
    assert strip_academic_titles("Sp.PD dr. Bambang Hermanto") == "Bambang Hermanto"
    assert strip_academic_titles("drg. Ratna Sari Dewi, Sp.KGA") == "Ratna Sari Dewi"
    assert strip_academic_titles("drh. Ahmad Dahlan") == "Ahmad Dahlan"
    assert strip_academic_titles("Sp. THT-BKL dr. Puguh Setyo Nurgoroho") == "Puguh Setyo Nurgoroho"
    assert strip_academic_titles("Prof. dr. Puguh Setyo Nurgoroho, Sp.THT-BKL") == "Puguh Setyo Nurgoroho"


def test_two_tier_deduplication():
    """
    Menguji dua lapis deduplikasi: DOI normalisasi (Lapis 1) dan Kemiripan Judul Fuzzy >= 88% (Lapis 2).
    """
    from src.transform.deduplicator import SemanticDeduplicator

    dedup = SemanticDeduplicator(fuzzy_threshold=88)

    # Lapis 1: DOI sama dengan variasi huruf besar / prefix URL
    rec1 = PublicationItem(
        title="Penerapan Telemedicine di Rumah Sakit",
        authors=["Puguh Setyo Nurgoroho"],
        year=2024,
        doi="10.1234/med.2024.01",
        source="Crossref",
        url="https://doi.org/10.1234/med.2024.01"
    )
    rec2_doi_dup = PublicationItem(
        title="Penerapan Telemedicine pada Layanan Kesehatan",
        authors=["Puguh Setyo N."],
        year=2024,
        doi="https://doi.org/10.1234/MED.2024.01",  # DOI Sama persis setelah dinormalisasi
        source="OpenAlex",
        url="https://doi.org/10.1234/med.2024.01"
    )

    doi_cleaned = dedup.deduplicate_by_doi([rec1, rec2_doi_dup])
    assert len(doi_cleaned) == 1

    # Lapis 2: Judul kembar >= 88% dengan atau tanpa DOI
    rec3 = PublicationItem(
        title="PENERAPAN TELEMEDICINE DI RUMAH SAKIT UMUM DAERAH",
        authors=["Puguh Setyo Nurgoroho"],
        year=2024,
        doi=None,
        source="Crossref",
        url="https://crossref.org"
    )
    rec4_title_dup = PublicationItem(
        title="Penerapan Telemedicine di Rumah Sakit Umum Daerah.",
        authors=["Puguh Setyo N."],
        year=2025,
        doi=None,
        source="OpenAlex",
        url="https://openalex.org"
    )

    title_cleaned = dedup.deduplicate_by_title_fuzzy([rec3, rec4_title_dup])
    assert len(title_cleaned) == 1


def test_cataloging_helpers_normalizer():
    """
    Menguji normalisasi bahasa ISO -> Indonesia, deskripsi fisik halaman,
    dan pemetaan fokus bidang keilmuan (journal_focus).
    """
    from src.transform.normalizer import (
        normalize_language,
        normalize_physical_description,
        normalize_journal_focus,
    )

    assert normalize_language("id") == "Indonesia"
    assert normalize_language("en") == "Inggris"
    assert normalize_language("ar") == "Arab"
    assert normalize_language("en-US") == "Inggris"
    assert normalize_language(None) is None

    assert normalize_physical_description("10", "22") == "hlm. 10-22"
    assert normalize_physical_description(1, None) is None
    assert normalize_physical_description(None, None) is None

    assert normalize_journal_focus(["Mathematics", "Applied Algebra"]) == "Matematika"
    assert normalize_journal_focus(["Islamic Theology"]) == "Agama"
    assert normalize_journal_focus(["Economics and Finance"]) == "Ekonomi dan Bisnis"
    assert normalize_journal_focus(["Educational Technology"]) == "Pendidikan"
    assert normalize_journal_focus(["Public Health", "Nursing"]) == "Kesehatan"
    assert normalize_journal_focus(["Agricultural Sciences"]) == "Pertanian"
    assert normalize_journal_focus([]) is None


def test_surgical_fixes_page_author_html_sanitation():
    """
    Menguji 3 perbaikan ringan (surgical fix):
    1. physical_description untuk halaman tunggal ('63-63' -> 'hlm. 63', '05007-05007' -> 'hlm. 05007').
    2. Sanitasi edge case AuthorNormalizer (superskrip Unicode, NIM, tanda hubung ber-spasi),
       tanpa merusak tanda hubung rapat marga ('Taroeno-Hariadi', 'Adi-Kusumo').
    3. html.unescape() & normalisasi non-breaking space (\xa0) pada title dan abstract di DataCleaner.
    """
    from src.transform.normalizer import normalize_physical_description
    from src.extract.crossref import CrossrefHarvester
    from src.transform.cleaner import clean_abstract_text

    # 1. Halaman tunggal vs rentang halaman
    assert normalize_physical_description("63", "63") == "hlm. 63"
    assert normalize_physical_description("05007", "05007") == "hlm. 05007"
    assert normalize_physical_description("63-63", None) == "hlm. 63"
    assert normalize_physical_description("05007-05007", None) == "hlm. 05007"
    assert normalize_physical_description("10", "25") == "hlm. 10-25"

    cr_item = CrossrefHarvester()._normalize_crossref_item({
        "title": ["Artikel Satu Halaman"],
        "author": [{"given": "Budi", "family": "Santoso"}],
        "issued": {"date-parts": [[2025]]},
        "page": "63-63",
        "type": "journal-article",
    })
    assert cr_item["physical_description"] == "hlm. 63"

    # 2. Sanitasi edge case AuthorNormalizer + proteksi nama bermarga
    assert strip_academic_titles("Ganies Riza Aristya¹") == "Ganies Riza Aristya"
    assert strip_academic_titles("Prof. Dr. Ganies Riza Aristya¹²³, M.Si.") == "Ganies Riza Aristya"
    assert strip_academic_titles("NIM.: 20101040030 Farah Bilqis Kansa") == "Farah Bilqis Kansa"
    assert strip_academic_titles("nim 190101001 Budi Hartono") == "Budi Hartono"
    assert strip_academic_titles("Widia - Setiawan") == "Widia Setiawan"
    assert strip_academic_titles("Dr. Siti Taroeno-Hariadi, M.Pd.") == "Siti Taroeno-Hariadi"
    assert strip_academic_titles("Adi-Kusumo") == "Adi-Kusumo"

    # 3. html.unescape() & \xa0 pada DataCleaner (title & abstract)
    raw_rec = {
        "title": "Analisis&nbsp;Kinerja&mdash;Sistem\xa0Informasi &amp; Data",
        "authors": ["Andi Wijaya"],
        "year": 2025,
        "abstract": "<p>Abstrak&nbsp;penelitian&mdash;tentang\xa0sistem&nbsp;&nbsp;akademik.</p>",
    }
    cleaned = DataCleaner.clean_record(raw_rec)
    assert cleaned is not None
    assert "\xa0" not in cleaned["title"]
    assert "\xa0" not in cleaned["abstract"]
    assert cleaned["title"] == "Analisis Kinerja—Sistem Informasi & Data"
    assert cleaned["abstract"] == "penelitian—tentang sistem akademik."
    assert clean_abstract_text("Uji&nbsp;coba&mdash;teks\xa0bersih") == "Uji coba—teks bersih"




