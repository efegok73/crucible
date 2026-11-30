# Changelog

All notable changes to the CRUCIBLE framework will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [7.4.0] - 2026-11-30

### Fixed & Hardened (Non-Agentic Web & Scholarly Transliteration Tolerance)
- **External Marker Scope Expansion (`L6`)** — Expanded `external_marker_re` detection in `crucible_linter.py` to inspect the 3rd column (`cols[2]`: `Kaynak Durumu & Türü`), ensuring `[DIŞ KAYNAK]` or `[EXTERNAL]` tags placed in the designated status column properly exempt rows from primary source matching.
- **Multi-Anchor Cell Sanitization (`L7`)** — Upgraded `clean_source` stripping regex to `r'`?\[P:[^\]]+\]`?'`, cleanly stripping comma-separated and ranged anchors (e.g. `[P:0018, P:0022]`) and preventing orphan bracket fragments (`P:0022]`) from triggering false `[FAIL: UNGROUNDED ARTIFACT]` errors.
- **Islamic Studies & Orientalist Transliteration Normalization (`L8`)** — Added `normalize_scholarly_transliteration` to bridge scholarly diacritic variants (`ż, ḍ -> d`, `ṣ -> s`, `ḥ, ḫ -> h`, `ṭ -> t`, `ẓ, ẕ -> z`, `ʿ, ʾ -> remove`, `ā, î, û -> a, i, u`) and collapsed spaced hyphens (`el - Medîne` -> `el-Medîne`), resolving false ungrounded alarms on Arabic/Islamic philosophy titles; expanded `_TR_ALPHA` character set.
- **PDF Line-Wrap Whitespace / Soft-Hyphen Quote Tolerance (`L9`)** — Introduced compact whitespace and soft-hyphen (`\xad`) fallback matching for quote verification, tolerating PDF extraction artifacts where line-wrapped words are split with internal spaces (e.g. `dev letlerine` vs. `devletlerine`).
- **Prompt Guards for Non-Agentic LLMs (`L10`)** — Hardened `templates/CRUCIBLE_WEB_PROMPT_TR.md` and `CRUCIBLE_WEB_PROMPT_EN.md` with explicit prohibitions against writing conceptual prose in the "Dayandığı Temel Kaynak" column and enforced canonical 4-column table headers.
- **Expanded Unit Tests (`L11`)** — Added 4 new regression tests to `scripts/test_crucible_linter.py` (34 total tests, 100% PASS; all 18 showcase cases and root Moncrieff report verified backward compatible).

## [7.3.0] - 2026-11-27

### Fixed & Hardened (3-Model Stress Test & L1–L5 Audit)
- **Backtick & Markdown Wrapper Quote Verification (`L1`)** — Expanded `quote_specs` in `crucible_linter.py` to parse backticked paragraph anchors (`` `[P:xxxx]` ``), inline italic/bold quote wrappers, parenthesized anchors, and multi-paragraph range citations `[P:xxxx–yyyy]`, closing the bypass that previously masked fabricated/inverted quotes; added line-break dehyphenation to neighbor-window locality checks.
- **Matrix Table Header Guard (`L2`)** — Restricted `in_matrix = True` activation in `validate_source_grounding` strictly to genuine Markdown table headers verified by a subsequent `|---|` separator row, preventing Triage or Damage tables from triggering phantom K8 grounding errors.
- **Triage Conflict Detection & Range Bounds (`L3`)** — Updated `validate_triage` to recognize `Layer 10` / `Katman 10` without literal `K`, attribute-containing subheadings (`Active Normative Layers`), and conflicting dual declarations (`[WARN: TRIAGE CONFLICT]` while preserving active checks); extended `[P:xxxx–yyyy]` range and comma-list validation for `[FAIL: INVALID PARAGRAPH INDEX]`.
- **Quantitative Audit Depth Guard (`L4`)** — Added `SHALLOW K4 AUDIT` detection (`--strict` error) when `K4` is active on a quantitative primary source without concrete statistical/sample-size extraction (`N=`, `OR=`, `p<`, `g=`, `CI`, `%`) outside the Triage section.
- **Zero-Paragraph Source Hard Failure (`EMPTY PRIMARY SOURCE`)** — Passing a scanned/empty `--source` document with 0 extractable paragraphs now fails validation deterministically instead of silently bypassing grounding checks.
- **Zero-Paragraph Indexer Failure (`index_source.py`)** — Exits with non-zero status (`exit 1`) on 0 extracted paragraphs instead of producing empty index files.

### Added & Refined
- **Autonomous Runtime Engine & Constitutional Parity (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, Web Prompts)** — Codified 5-step execution protocol (mandatory indexing & non-empty scope verification, unconditional 3-phase pauses, sealed outputs, and optional Stage 2 `_TR` translation), **Single-Document External Competency Limits (Class 1 Rules vs. Class 2 Surgeon Verification Candidates)**, and **Anchored Audit Cockpit / Zero-Redundancy** standards (`L5`).
- **Expanded Unit Tests** — Added 6 hardening regression tests (`L1–L5` + `EMPTY PRIMARY SOURCE`) to `scripts/test_crucible_linter.py` (30 total tests, 100% PASS).
- **v7.3 Showcase Refresh (`Gemini 4 Hydrogen Extra High`)** — Regenerated all 18 showcase evaluations (`showcase/en/` & `showcase/tr/`) directly against full-text indexed primary sources under strict Single-Document Grounding (`L1–L5`) and updated HTML verification seals (including 345-page Tesseract OCR grounding for Case 04).

## [7.2.0] - 2026-11-21

### Fixed & Hardened (Adli Reçete Uygulaması)
- **Paragraf Sınır Aşımı Sertleştirmesi (`[P:xxxx]`)** — Metinde olmayan veya toplam paragraf sayısını aşan indeksler (`p_idx > max_para` veya `p_idx <= 0`) uyarıdan derlemeyi durduran kesin hataya (`[FAIL: INVALID PARAGRAPH INDEX]`) dönüştürüldü.
- **Akademik Sayfa Referansı Temizliği** — K8 İddia-Kaynak matrisinde yer alan `[Sayfa 116]`, `[p. 45]`, `[pp. 12-14]` gibi editoryal referanslar otomatik temizlenerek yapay hayalet referans (`[FAIL: UNGROUNDED ARTIFACT]`) hataları önlendi.
- **Alıntı Doğrulama ve Blok Pasaj Genişletmesi** — Alıntı doğrulama aralığı `15-600` karaktere genişletildi; markdown blok alıntıları (`> [P:xxxx] "..."`) için tam tırnak ve paragraf doğrulama desteği getirildi.
- **PyMuPDF (`fitz`) Öncelikli Yükleyici** — `load_source` ve `index_source.py` içine PyMuPDF entegre edilerek AES şifreli ve karmaşık dizgili PDF'lerin hasarsız ve bağımlılık hatası üretmeden okunması sağlandı (pypdf/PyPDF2 fallback olarak korundu).
- **Çok Dilli Akademik Stop-Words Kümesi** — Latince, Almanca ve Fransızca yaygın akademik bağlaç ve edatlar (`et`, `in`, `de`, `ad`, `und`, `der`, `die`, `das`, `le`, `la`, `les` vb.) eklenerek yabancı dildeki kaynak denetimlerinde sahte hayalet referans alarmları engellendi.
- **Triyaj Pasif Blok Kapsam İzolasyonu** — Dışlanan bir katmanın açıklamasında geçen genel terimlerin (ör. K5 pasif satırında geçen `tarihsel` kelimesi) aktif K8 katmanını sessizce silmesi engellendi; satır bazlı hedef katman tespiti getirildi.
- **Tüm Katmanlar İçin Kanıt İmzası (`LAYER_ARTIFACTS`)** — K2, K3, K6, K7, K9, K10 katmanları için tanımlayıcı belirteçler eklenerek 10 katmanın tamamı linter denetim ağına alındı.
- **Tek Doğruluk Kaynağı (`benchmark_extractor.py`)** — Heuristik 200 karakterlik katman sayacı kaldırılarak doğrudan `CrucibleLinter` sınıfına bağlandı; M1 katman sayımı deterministik hale getirildi.
- **Yekpare Sürüm ve Yol Senkronizasyonu** — `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `LIMITATIONS.md` ve şablonlar tek bir `v7.2` standardında eşitlendi; hayalet yerel yollar bağımsız repo yapısına uyarlandı.
- **Genişletilmiş Birim Testleri** — `test_crucible_linter.py` süitine 5 yeni adli güvenlik testi eklendi (toplam 24 test, %100 PASS).

## [7.1.0] - 2026-11-20

### Fixed & Hardened
- **Hayalet Referans AND Mantığı (Linter Güvenliği)** — K8 matrisinde tek kelimelik gevşek `OR` eşleşmesi kaldırılarak, uydurma kaynakların (`Tamamen Hayali Selme Kodeksi`) tek bir kelime üzerinden linter'ı delmesi engellendi; çoklu token `AND` eşiği getirildi.
- **Tablo Durum Sızıntısı İzolasyonu (`in_matrix` Bug'ı)** — Markdown tabloları satır satır izole edilerek, K8 matrisinden sonraki bölümlerde (Hasar Raporu, Cerrah Kartı vb.) yer alan tabloların K8 zannedilmesi ve meşru raporların haksız yere `[FAIL: UNGROUNDED ARTIFACT]` alması önlendi.
- **Doğrudan PDF Desteği** — `crucible_linter.py` motoruna `pypdf`/`PyPDF2` entegre edilerek `.pdf` kaynak metinlerinin ikili akış olarak çökmesi engellendi; yerel PDF'ler doğrudan zemin metin olarak desteklendi.
- **Türkçe Karakter Desteği (`tr_lower`)** — Standart Python `.lower()` dönüşümünün ürettiği `İ/I` harf anomalisi giderildi; Türkçe kaynaklardaki terimlerin sessizce eşleşme hatası vermesi önlendi.
- **Alıntı Doğrulamasında Paragraf Yakınlığı ve Kesme İşareti Tamiri** — Tırnak içi alıntıların kesme işaretleriyle (`Zuhayr'ın`, `author's`) kırılması önlendi, alıntının beyan edilen `[P:xxxx]` paragrafında (±1 komşu aralığında) bulunması denetlendi; paragraf kayması uyarıları eklendi.
- **Koşulsuz Mühür Düzeltmesi** — Kaynak verilip doğrulanmadığında veya kısmi kaldığında mühre otomatik "Sıfır Hayalet Referans" yazılması engellendi; sadece 100% zemin doğrulamasından geçen raporlara tam onay damgası verildi.

### Added
- **Deterministik Paragraf İndeksleyici (`scripts/index_source.py`)** — `.pdf`, `.docx`, `.txt`, `.md` birincil metinlerini `crucible_linter.py` ile birebir aynı kurallarla `[P:0001]...` formatında indeksleyen CLI aracı eklendi.
- **Dinamik Benchmark Denetimi** — `scripts/benchmark_extractor.py` dosyasındaki sabitlenmiş `✅ PASS` kaldırılarak gerçek linter motoru entegre edildi; safsata sayımına olumsuzlama/kaçınma filtresi getirildi.
- **Genişletilmiş Birim Testleri** — `scripts/test_crucible_linter.py` süitine 4 yeni güvenlik testi eklendi (toplam 16 test, %100 PASS).
- **CI/CD Birim Test Entegrasyonu** — GitHub Actions (`ci.yml`) iş akışına `test_crucible_linter.py` testi ve `requirements.txt` bağımlılık kurulumu eklendi.

### Deprecated & Cleaned
- **20-25 Sayfa Atomizasyon Fiyaskosu İptali** — 1M+ bağlam pencereli modellerde bağlam bütünlüğünü imha eden iki aşamalı Target Dossier boru hattı (`05_TWO_STAGE...`) metodolojik olarak feshedildi ve otopsi şerhiyle arşivlendi.
- **Zombi Dosya Temizliği** — `config/` altındaki 2 Ekim tarihli kopyalanmış eski `.cursorrules`, `AGENTS.md` ve `CLAUDE.md` dosyaları kaldırıldı.

## [7.0.0] - 2026-10-30

### Added
- **Grounded Source Cross-Checking Engine (`--source`)** — Deterministik linter artık birincil kaynak belgesini (`.docx`, `.txt`, `.md`) doğrudan okuyarak rapordaki iddiaları zemin metinle doğrular.
- **Sıfır Hayalet Referans Kalkanı (Zero-Hallucination Guard)** — K8 İddia-Kaynak matrisinde yer alan birincil nesnelerin kaynak belgede fiilen var olup olmadığını denetler. Metinde bulunmayan ve `[DIŞ KAYNAK]` etiketi taşımayan hayalet referanslarda derleme anında `[FAIL: UNGROUNDED ARTIFACT]` ile durdurulur.
- **Paragraf Çıpası ve Tırnak İçi Alıntı Doğrulaması (`[P:xxxx]`)** — Raporda tırnak içinde verilen doğrudan alıntıların birincil kaynak metinde kelimesi kelimesine var olduğunu deterministik olarak doğrular. Uydurma alıntılar `[FAIL: UNVERIFIED QUOTE]` ile engellenir.
- **Epistemik İndeks ve Yapı Haritası Protokolü (Registry Protocol)** — v6.0'ın metnin %97'sini silerek bağlam atomizasyonuna ve saman adam üretimine yol açan kayıplı "Hedef Tahtası" özeti kaldırıldı; yerine metni yok etmeden paragraf kütüğü çıkaran v7 İndeks formatı getirildi.
- **Şeytanın Savunmanı Filtresi (Adversarial Defense / Anti-Strawman)** — Yazarın kendi metninde zaten tartıştığı veya şerh düştüğü hususların modele "yeni kusur" gibi atfedilmesini engelleyen zorunlu karşı-denetim kuralı.
- **v7.0 Zemin Çıpalı Mühür** — Derlenen HTML raporlarına birincil kaynak adı, paragraf sayısı ve sıfır hayalet referans tescilini içeren yeşil mühür damgası.
- **Yeni Birim Testleri** — `scripts/test_crucible_linter.py` dosyasına kaynak zemin doğrulamasını, hayalet referans yakalamayı, dış kaynak istisnalarını ve alıntı kontrolünü test eden 4 yeni birim test eklendi (toplam 12 test).

## [6.0.0] - 2026-10-04

### Added

- **10-Layer Normative Architecture (v6)** — Complete epistemic auditing gauntlet with dynamic triage matrix for multi-disciplinary academic analysis.
  - L1: Epistemic Virtue & Sycophancy Filter
  - L2: Steelmanning & Dialectical Reconstruction
  - L3: Hermeneutics & Lexical Hygiene
  - L4: Bayesian Probabilities & Statistical Triaging
  - L5: Experimental Design, Counterfactuals & Confounders
  - L6: Systematic Review & Evidence Hierarchies
  - L7: Game Theory & DMDU Decision Science
  - L8: Historical & Archival Source Criticism
  - L9: Computational Simulation & Agent-Based Models
  - L10: Auto-Falsification & Epistemic Damage Report
- **Deterministic Python Linter** (`scripts/crucible_linter.py`) — Validates report structural compliance, rhetorical hygiene, and dynamic triage integrity before sealing.
- **9 Showcase Monographies** — Stress-tested across 5 academic disciplines (Philosophy, Psychoanalysis, Clinical Epidemiology, Historiography, Climatology). Available in English and Turkish (`showcase/en/`, `showcase/tr/`).
- **9 Benchmark Target Dossiers** (`benchmarks/en/`) — Structured evidence packages for reproducible auditing.
- **Two-Stage Extraction Protocol** — Decoupled pipeline: Stage 1 (Target Dossier Extraction) → Stage 2 (Crucible Forensic Audit). Prevents smoothing error and pipeline collapse.
- **Linguistic Asymmetry Documentation** (`docs/en/03_…`, `04_…`, `05_…`) — Empirical analysis of transformer tokenization bottlenecks in agglutinative languages.
- **Dual Operating Pathways** — Path A (Web/Cloud: Gemini, Claude, ChatGPT) and Path B (Agentic IDE: Antigravity, Cursor, Claude Code).
- **Template Files** — `CRUCIBLE_EXTRACTION_DIRECTIVE.md` and `CRUCIBLE_WEB_PROMPT_EN.md` for immediate deployment.
- **GitHub Actions CI** (`.github/workflows/ci.yml`) — Automated linter validation on push and PR.
- **Multi-agent constitution files** — `.cursorrules`, `AGENTS.md`, `CLAUDE.md` for IDE-native deployment.
- **MIT License** for open-source distribution.
- **README** in English and Turkish (`README.md`, `README_TR.md`).

### Changed

- N/A (initial open-source release).

### Fixed

- N/A (initial open-source release).

### Known Limitations

- Dense mathematical formalism (pure theorem proofs) may exceed analytical capacity.
- Single-session processing of 400+ page manuscripts risks pipeline collapse; two-stage decoupling is mandatory.
- Agglutinative language tokenization (e.g., Turkish) degrades analytical resolution by ~50% compared to English-native execution.
- Model weight updates by AI providers can silently alter CRUCIBLE performance; cross-model validation is recommended.

[6.0.0]: https://github.com/efegok73/crucible/releases/tag/v6.0.0
