#!/usr/bin/env python3
"""
CRUCIBLE v7.4 — Grounded Deterministic Epistemic Audit Linter
=============================================================
Parses AI-generated CRUCIBLE analysis reports and enforces
constitutional compliance through structural, rhetorical,
layer-specific, and source-grounded validation.

Fixes addressed:
- Z1-Z10 (v6.0: hollow sections, triage group capture, scope leak,
  narrow terms, Turkish word boundaries, lang detection, verification
  seal, testability, sys.exit, MathJax/regex ordering).
- v7.0-v7.4 Zero-Vulnerability Grounding:
  * Primary source cross-checking via --source (pdf/docx/txt/md).
  * PyMuPDF (fitz) priority loading with pypdf / PyPDF2 fallbacks.
  * Multi-token AND logic for Claim-Source Matrix artifact grounding.
  * Explicit layer scope isolation preventing passive block collisions.
  * Bracketed paragraph citation and expanded quote verification ([P:xxxx]).
  * Hardened citation bounds checking (out-of-bounds index produces compile ERROR).
  * Academic page reference stripping ([Sayfa 116], [p. 45]).
  * Multilingual stop-words support (Latin, German, French, Turkish, English).
  * Full 10-layer artifact coverage (K1 through K10).
  * Segregated external comparison tagging ([DIŞ KAYNAK] / [EXTERNAL]).
  * Substrate Parity Gate (L_source = L_audit -> L_target).

Usage:
  python crucible_linter.py report.md
  python crucible_linter.py report.md --source document.docx
  python crucible_linter.py report.md --source document.docx --strict
  python crucible_linter.py report.md --json
  python crucible_linter.py report.md --source document.docx --json -o results.json
"""

import os
import sys
import re
import json
import hashlib
import unicodedata
import argparse
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Set

try:
    import markdown
except ImportError:
    markdown = None

try:
    import docx
except ImportError:
    docx = None

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

def tr_lower(text: str) -> str:
    """Turkish-aware case folding: İ -> i, I -> ı."""
    if not text:
        return ""
    return text.replace('İ', 'i').replace('I', 'ı').lower().replace('\u0307', '')

def tr_upper(text: str) -> str:
    """Turkish-aware upper casing: i -> İ, ı -> I."""
    if not text:
        return ""
    return text.replace('i', 'İ').replace('ı', 'I').upper()

def normalize_scholarly_transliteration(text: str) -> str:
    """Normalize Islamic studies / Orientalist / Arabic / Ottoman transliteration characters,
    diacritics, ligatures, and spaced hyphens (e.g. 'el - Medînetü’l - fâżıla' -> 'el-medinetu'l-fadila').
    """
    if not text:
        return ""
    char_map = {
        'ż': 'd', 'Ż': 'd', 'ḍ': 'd', 'Ḍ': 'd',
        'ṣ': 's', 'Ṣ': 's',
        'ḥ': 'h', 'Ḥ': 'h', 'ḫ': 'h', 'Ḫ': 'h',
        'ṭ': 't', 'Ṭ': 't',
        'ẓ': 'z', 'Ẓ': 'z', 'ẕ': 'z', 'Ẕ': 'z',
        'ṯ': 's', 'Ṯ': 's',
        'ʿ': '', 'ʾ': '', '‘': '', '’': "'", '`': "'",
        'ā': 'a', 'Ā': 'a', 'â': 'a', 'Â': 'a',
        'ī': 'i', 'Ī': 'i', 'î': 'i', 'Î': 'i',
        'ū': 'u', 'Ū': 'u', 'û': 'u', 'Û': 'u',
    }
    res = text
    for src, dst in char_map.items():
        res = res.replace(src, dst)
    # Collapse spaced hyphens often found in PDF ligatures (e.g. 'el - Medîne' -> 'el-Medîne')
    res = re.sub(r'\s*-\s*', '-', res)
    return unicodedata.normalize('NFKD', res)

def detect_text_language(text: str) -> str:
    """Universal multi-lingual script and stop-word language detector.
    Supports CJK (zh), Arabic (ar), Cyrillic (ru), Hebrew (he), Japanese (ja),
    and Latin script languages: Turkish (tr), English (en), German (de), French (fr), Spanish (es).
    """
    if not text:
        return 'en'

    # 1. Non-Latin script checks
    kana_count = len(re.findall(r'[\u3040-\u309f\u30a0-\u30ff]', text))
    if kana_count >= 15:
        return 'ja'

    cjk_count = len(re.findall(r'[\u4e00-\u9fff]', text))
    if cjk_count >= 20:
        return 'zh'

    arabic_count = len(re.findall(r'[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]', text))
    if arabic_count >= 20:
        return 'ar'

    cyrillic_count = len(re.findall(r'[\u0400-\u04ff]', text))
    if cyrillic_count >= 25:
        return 'ru'

    hebrew_count = len(re.findall(r'[\u0590-\u05ff]', text))
    if hebrew_count >= 20:
        return 'he'

    # 2. Latin script stop-word & specific character distribution
    tr_chars = len(re.findall(r'[çÇğĞıİöÖşŞüÜ]', text))
    scores: Dict[str, int] = {
        'tr': len(re.findall(r'(?<![a-zA-ZçÇğĞıİöÖşŞüÜâÂîÎûÛ])(?:ve|bir|bu|ile|için|olan|ise|olarak|ancak|çünkü|değil|kadar|gibi|tarafından|göre|neden|sonuç)(?![a-zA-ZçÇğĞıİöÖşŞüÜâÂîÎûÛ])', text, re.IGNORECASE)) + (tr_chars * 2),
        'en': len(re.findall(r'\b(?:the|and|is|are|this|that|which|with|from|but|not|has|have|was|were|for|in|on|at|by|an)\b', text, re.IGNORECASE)),
        'de': len(re.findall(r'\b(?:und|der|die|das|ist|ein|eine|für|mit|auf|nicht|auch|sich|dem|den|des|oder|aber)\b', text, re.IGNORECASE)) + len(re.findall(r'[äÄöÖüÜß]', text)),
        'fr': len(re.findall(r'\b(?:et|le|la|les|est|un|une|des|pour|dans|pas|qui|que|sont|sur|avec|plus|par)\b', text, re.IGNORECASE)) + len(re.findall(r'[éÉèÈêÊàÀçÇùÙ]', text)),
        'es': len(re.findall(r'\b(?:el|la|los|las|es|un|una|del|por|con|que|no|se|como|para|en|más|pero)\b', text, re.IGNORECASE)) + len(re.findall(r'[ñÑáÁéÉíÍóÓúÚ¿¡]', text)),
    }

    detected = max(scores, key=scores.get)  # type: ignore[arg-type]
    if scores[detected] == 0:
        detected = 'en'
    return detected

# ═══════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════

MIN_SECTION_WORDS = 15        # Z1: Minimum words for a non-hollow section
MIN_PAYLOAD_LINES = 30        # Minimum report length (lines)
MIN_PAYLOAD_CHARS = 1500      # Minimum report length (characters)

# Z5: Turkish-aware word boundary (replaces fragile \b), includes Islamic studies & Orientalist transliteration
_TR_ALPHA = r'a-zA-ZçÇğĞıİöÖşŞüÜâÂîÎûÛżŻḍḌṣṢḥḤḫḪṭṬẓẒẕẔṯṮāĀīĪūŪ'
_WB_L = rf'(?<![{_TR_ALPHA}])'   # left boundary
_WB_R = rf'(?![{_TR_ALPHA}])'    # right boundary

# ═══════════════════════════════════════════════════════════════════
# CORE SECTION DEFINITIONS (TR / EN canonical names)
# ═══════════════════════════════════════════════════════════════════

CORE_SECTIONS = [
    {
        'id': 'triage',
        'name_tr': 'EPİSTEMOLOJİK TRİYAJ',
        'name_en': 'EPISTEMIC TRIAGE',
        'pattern': r'\[?\s*(?:EP[İI]STEMOLOJ[İI]K\s+TR[İI]YAJ|EPISTEMIC\s+TRIAGE)\s*\]?',
        'min_words': 20,
    },
    {
        'id': 'steelman',
        'name_tr': 'ÇELİK ADAM',
        'name_en': 'STEELMANNING',
        'pattern': r'(?:ÇEL[İI]K\s+ADAM|STEELMAN(?:NING|NED|S)?)',
        'min_words': 30,
    },
    {
        'id': 'falsification',
        'name_tr': 'OTO-FALSİFİKASYON',
        'name_en': 'AUTO-FALSIFICATION',
        'pattern': r'(?:OTO-FALS[İI]F[İI]KASYON|B[İI]L[İI][ŞS]SEL\s+ÖZ-DENET[İI]M|AUTO-FALSIFICATION|EPISTEMIC\s+SELF-AUDIT|FALSIFIAB(?:LE|ILITY))',
        'min_words': 20,
    },
    {
        'id': 'damage',
        'name_tr': 'HASAR RAPORU',
        'name_en': 'DAMAGE REPORT',
        'pattern': r'(?:HASAR\s+RAPORU|ASGAR[İI]\s+EP[İI]STEM[İI]K\s+BEDEL|DAMAGE\s+REPORT|EPISTEMIC\s+TOLL|MINIMAL\s+EPISTEMIC\s+COST)',
        'min_words': 15,
    },
    {
        'id': 'surgeon',
        'name_tr': 'CERRAH DENETİM KARTI',
        'name_en': 'SURGEON CHECKLIST',
        'pattern': r'(?:CERRAH\s+(?:DENET[İI]M\s+)?KART|SURGEON(?:\'S)?\s+(?:AUDIT\s+)?(?:CARD|CHECKLIST))',
        'min_words': 10,
    },
]

# ═══════════════════════════════════════════════════════════════════
# Z4: EXPANDED FORBIDDEN TERMS (multilingual)
# ═══════════════════════════════════════════════════════════════════

FORBIDDEN_TERMS: Dict[str, list] = {
    'tr': [
        ('şüphesiz*',                    rf'{_WB_L}[şs]üphesiz\w*'),
        ('tartışmasız*',                 rf'{_WB_L}tart[ıi][şs]mas[ıi]z\w*'),
        ('kesinlikle kanıtlanmıştır',    r'kesinlikle\s+kan[ıi]tlanm[ıi][şs]t[ıi]r'),
        ('kesinlikle ispatlanmıştır',    r'kesinlikle\s+ispatlanm[ıi][şs]t[ıi]r'),
        ('entelektüel sahtekarlık',      r'entelektüel\s+sahtekarl[ıi]k'),
        ('infaz',                        rf'{_WB_L}[iıİI]nfaz{_WB_R}'),
        ('hiçbir şüpheye yer bırakmaz', r'hi[çc]bir\s+[şs]üpheye\s+yer\s+b[ıi]rakm'),
        ('bilimsel gerçektir',           r'bilimsel\s+ger[çc]ektir'),
        ('tartışma götürmez',            r'tart[ıi][şs]ma\s+götürmez'),
        ('reddedilemez*',                rf'{_WB_L}reddedilemez\w*'),
    ],
    'en': [
        ('undoubtedly',                   r'\bundoubtedly\b'),
        ('indisputable/indisputably',     r'\bindisputabl[ey]\b'),
        ('absolutely proven',             r'\babsolutely\s+proven\b'),
        ('beyond doubt',                  r'\bbeyond\s+(?:any\s+|all\s+)?doubt\b'),
        ('unquestionable/unquestionably', r'\bunquestionabl[ey]\b'),
        ('irrefutable/irrefutably',       r'\birrefutabl[ey]\b'),
        ('incontrovertible',              r'\bincontrovertibl[ey]\b'),
        ('proves conclusively',           r'\bproves?\s+conclusively\b'),
        ('undeniable/undeniably',         r'\bundeniab(?:le|ly)\b'),
        ('definitively establishes',      r'\bdefinitively\s+establish(?:es|ed)?\b'),
        ('it is certain that',            r'\bit\s+is\s+certain\s+that\b'),
    ],
    'de': [
        ('zweifellos',     r'\bzweifellos\b'),
        ('unbestreitbar',  r'\bunbestreitbar\w*\b'),
        ('unwiderlegbar',  r'\bunwiderlegbar\w*\b'),
        ('steht fest',     r'\bsteht\s+fest\b'),
    ],
    'fr': [
        ('sans aucun doute', r'\bsans\s+aucun\s+doute\b'),
        ('incontestable',    r'\bincontestabl[e]\w*\b'),
        ('irréfutable',      r'\birr[ée]futabl[e]\w*\b'),
    ],
    'es': [
        ('indudablemente', r'\bindudablemente\b'),
        ('irrefutable',    r'\birrefutablemente?\b'),
        ('incuestionable', r'\bincuestionable(?:mente)?\b'),
    ],
}

# ═══════════════════════════════════════════════════════════════════
# LAYER-SPECIFIC ARTIFACT SIGNATURES (V6 Alignment)
# ═══════════════════════════════════════════════════════════════════

LAYER_TRIGGERS: Dict[str, list] = {
    'K1':  [r'K1\b', r'Katman\s*1\b', r'Layer\s*1\b', r'Persona', r'Formel\s+Mant[ıi]k', r'Formal\s+Logic'],
    'K2':  [r'K2\b', r'Katman\s*2\b', r'Layer\s*2\b', r'Yöntem\s+[İI]lkeleri', r'Felsefi\s+Metot', r'Philosophical\s+Method', r'Steelman', r'Falsification'],
    'K3':  [r'K3\b', r'Katman\s*3\b', r'Layer\s*3\b', r'Yap[ıi]sal\s+Güvence', r'Hermeneutic', r'Tutarl[ıi]l[ıi]k', r'Consistency'],
    'K4':  [r'K4\b', r'Katman\s*4\b', r'Layer\s*4\b', r'Nicel', r'Quantitative', r'Bayes', r'Statist'],
    'K5':  [r'K5\b', r'Katman\s*5\b', r'Layer\s*5\b', r'Deneysel', r'Experimental', r'Nedensellik', r'Causal'],
    'K6':  [r'K6\b', r'Katman\s*6\b', r'Layer\s*6\b', r'Sistematik\s+Derleme', r'Systematic\s+Review', r'Retorik', r'Rhetoric'],
    'K7':  [r'K7\b', r'Katman\s*7\b', r'Layer\s*7\b', r'A[çc][ıi]k\s+Bilim', r'Open\s+Science', r'Tekrar(?:lanabilirlik)?', r'Replicat', r'DMDU\b', r'Karar\s+Bilimi', r'Decision\s+Science', r'Belirsizlik', r'Uncertainty'],
    'K8':  [r'K8\b', r'Katman\s*8\b', r'Layer\s*8\b', r'Tarihsel', r'Historical', r'Disciplinary\s+Matrix', r'Kaynak\s+Tenkit', r'Source\s+Criticism'],
    'K9':  [r'K9\b', r'Katman\s*9\b', r'Layer\s*9\b', r'Hesaplamal[ıi]', r'Computational', r'\bAI\b'],
    'K10': [r'K10\b', r'Katman\s*10\b', r'Layer\s*10\b', r'Karma[şs][ıi]kl[ıi]k', r'Complexity', r'Geni[şs]letilmi[şs]\s+Etik', r'Post-Mortem', r'Reporting'],
}

LAYER_ARTIFACTS: Dict[str, dict] = {
    'K1': {
        'name': 'Formal Logic / Persona',
        'markers': [r'(?:P[1-9]|Öncül|Premise|Sonuç|Conclusion|modus\s+ponens|modus\s+tollens|syllogism|k[ıi]yas|Persona)'],
        'desc': 'formal logic / persona markers',
    },
    'K2': {
        'name': 'Steelmanning & Falsification',
        'markers': [r'(?:ÇEL[İI]K\s+ADAM|STEELMAN|Falsif|Yanl[ıi][şs]lan|Kar[şs][ıi]-Tez|Counter-Thesis|Aksiyom)'],
        'desc': 'steelmanning / falsification markers',
    },
    'K3': {
        'name': 'Hermeneutics, Lexical Hygiene & Consistency',
        'markers': [r'(?:Hermen|Kavramsal\s+Hijyen|Lexical\s+Hygiene|E[şs]seslilik|Equivocation|Motte-and-bailey|Vekil\s+S[ıi][çc]ramas[ıi]|Proxy\s+Leap|Tutarl[ıi]l[ıi]k|Consistency)'],
        'desc': 'hermeneutic / lexical hygiene markers (equivocation, proxy leap, motte-and-bailey)',
    },
    'K4': {
        'name': 'Bayesian / Quantitative Statistics',
        'markers': [r'(?:P\s*\(|Bayes|posterior|prior|olasılık|probability|güven\s+aralığı|confidence\s+interval|p[\s-]?değer|p[\s-]?value|etki\s+büyüklüğü|effect\s+size)'],
        'desc': 'statistical/Bayesian markers (P(), confidence intervals, effect sizes)',
    },
    'K5': {
        'name': 'Causality & Experimental Design',
        'markers': [r'(?:nedensellik|causal|Bradford\s+Hill|DAG|confounder|karıştırıcı|mekanizma|mechanism|korelasyon.*nedensellik|correlation.*causation)'],
        'desc': 'causal analysis markers (Bradford Hill, DAG, confounders)',
    },
    'K6': {
        'name': 'Evidence Hierarchies & Systematic Review',
        'markers': [r'(?:GRADE|AMSTAR|Kan[ıi]t\s+Hiyerar[şs]isi|Evidence\s+Hierarch|Sistematik\s+Derleme|Systematic\s+Review|Meta-analiz|Meta-analysis|Yal[ıi]n\s+Tekrar|Publication\s+Bias)'],
        'desc': 'evidence hierarchy markers (GRADE, systematic review, publication bias)',
    },
    'K7': {
        'name': 'Decision Science & Deep Uncertainty (DMDU)',
        'markers': [r'(?:DMDU|Karar\s+Bilimi|Decision\s+Science|Derin\s+Belirsizlik|Deep\s+Uncertainty|Oyun\s+Kuram[ıi]|Game\s+Theory|A[çc][ıi]k\s+Bilim|Open\s+Science|Pre-registration|Tekrarlanabilirlik|Replicability)'],
        'desc': 'decision science / DMDU / open science markers',
    },
    'K8': {
        'name': 'Disciplinary Matrix & Source Criticism',
        'markers': [r'(?:KAYNAK\s+TENK[İI]T|SOURCE\s+CRITICISM|DI[ŞS]\s+TENK[İI]T|[İI][ÇC]\s+TENK[İI]T|CLAIMS?-SOURCE|D[İI]S[İI]PL[İI]NER\s+MATR[İI]S|DISCIPLINARY\s+MATRIX)'],
        'desc': 'source criticism section / disciplinary matrix',
        'requires_table': True,
        'table_patterns': [
            r'\|\s*.*?(?:Tez|İddia|Thesis|Claim|Evidence|Kanıt).*?\|.*?Source|Kaynak.*?\|',
            r'\|\s*.*?(?:Kaynak\s+Durumu|Source\s+Status|Data\s+Type|Epistemic\s+Weight).*?\|',
            r'\|\s*.*?(?:Metodolojik\s+Hüküm|Methodological\s+Verdict|Assessment).*?\|',
        ],
    },
    'K9': {
        'name': 'Computational Models & AI Verification',
        'markers': [r'(?:Hesaplamal[ıi]|Computational|Sim[üu]lasyon|Simulation|Ajan\s+Bazl[ıi]|Agent-Based|Algoritm|Yapay\s+Zek[aâ]|Machine\s+Learning|LLM)'],
        'desc': 'computational / algorithmic markers (simulation, agent-based models, AI)',
    },
    'K10': {
        'name': 'Complexity, Extended Ethics & Auto-Falsification',
        'markers': [r'(?:HASAR\s+RAPORU|DAMAGE\s+REPORT|ASGAR[İI]\s+EP[İI]STEM[İI]K\s+BEDEL|EPISTEMIC\s+TOLL|MINIMAL\s+EPISTEMIC\s+COST|Karma[şs][ıi]kl[ıi]k|Complexity|Geni[şs]letilmi[şs]\s+Etik|Extended\s+Ethics|CERRAH|SURGEON)'],
        'desc': 'damage report / epistemic toll / surgeon checklist markers',
    },
}

PASSIVE_MARKERS = re.compile(
    r'(?:PAS[İI]F|DEAKT[İI]F|EXCLUDED|INACTIVE|D[IİI][ŞS]LANDI|hari[çc]|kapsam\s+d[ıi][şs][ıi]|⛔|❌)',
    re.IGNORECASE
)
ACTIVE_MARKERS = re.compile(
    r'(?:AKT[İI]F|ACTIVE|D[AÂ]H[İI]L|✅|☑)',
    re.IGNORECASE
)


# ═══════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════

@dataclass
class LintResult:
    """Structured validation result."""
    path: str
    lines: int
    chars: int
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: List[str] = field(default_factory=list)
    detected_language: str = 'unknown'
    active_layers: List[str] = field(default_factory=list)
    passed: bool = False
    source_path: Optional[str] = None
    source_paragraphs: int = 0
    source_language: Optional[str] = None
    substrate_parity: bool = True
    grounded: bool = False
    grounding_errors: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'path': self.path,
            'filename': os.path.basename(self.path),
            'lines': self.lines,
            'chars': self.chars,
            'errors': self.errors,
            'warnings': self.warnings,
            'info': self.info,
            'detected_language': self.detected_language,
            'active_layers': self.active_layers,
            'passed': self.passed,
            'source_path': self.source_path,
            'source_paragraphs': self.source_paragraphs,
            'source_language': self.source_language,
            'substrate_parity': self.substrate_parity,
            'grounded': self.grounded,
            'error_count': len(self.errors),
            'warning_count': len(self.warnings),
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }


@dataclass
class ParsedSection:
    """A markdown heading and its body content."""
    level: int
    title: str
    body: str
    line: int
    word_count: int


# ═══════════════════════════════════════════════════════════════════
# LINTER ENGINE
# ═══════════════════════════════════════════════════════════════════

class CrucibleLintError(Exception):
    """Raised for unrecoverable linter errors."""


class CrucibleLinter:
    """CRUCIBLE v7.0 Grounded Deterministic Epistemic Audit Linter.

    Instantiate with a file path and optional primary source document path,
    call validate(), then optionally compile_html().
    """

    def __init__(
        self,
        md_path: str,
        source_path: Optional[str] = None,
        strict: bool = False,
        allow_localized: bool = False,
        parent_audit: Optional[str] = None
    ):
        self.md_path = os.path.abspath(md_path)
        self.source_path = os.path.abspath(source_path) if source_path else None
        self.strict = strict
        self.allow_localized = allow_localized
        self.parent_audit = os.path.abspath(parent_audit) if parent_audit else None

        if not os.path.exists(self.md_path):
            raise FileNotFoundError(f"Target file not found: {self.md_path}")

        with open(self.md_path, 'r', encoding='utf-8') as f:
            self.lines: List[str] = f.readlines()
        self.full_text: str = "".join(self.lines)

        self.result = LintResult(
            path=self.md_path,
            lines=len(self.lines),
            chars=len(self.full_text),
            source_path=self.source_path,
        )

        self.sections: List[ParsedSection] = []
        self.triage_body: Optional[str] = None
        self.active_layers: Set[str] = set()

        self.source_paragraphs: List[str] = []
        self.source_full_text: str = ""
        if self.source_path:
            self.load_source()

    def load_source(self):
        """Loads primary source document (.pdf, .docx, .txt, .md) for grounding verification."""
        if not os.path.exists(self.source_path):
            raise FileNotFoundError(f"Primary source file not found: {self.source_path}")

        ext = os.path.splitext(self.source_path)[1].lower()
        if ext == '.pdf':
            # PDF loader with PyMuPDF (fitz) priority, falling back to pypdf / PyPDF2
            loaded = False
            try:
                import fitz
                doc = fitz.open(self.source_path)
                paras = []
                for page in doc:
                    text = page.get_text()
                    if text:
                        text = text.replace('\x00', '')
                        page_paras = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
                        paras.extend(page_paras)
                if paras:
                    self.source_paragraphs = paras
                    self.source_full_text = "\n\n".join(paras)
                    loaded = True
            except Exception:
                pass

            if not loaded:
                try:
                    reader = None
                    try:
                        import pypdf
                        reader = pypdf.PdfReader(self.source_path)
                    except ImportError:
                        try:
                            import PyPDF2
                            reader = PyPDF2.PdfReader(self.source_path)
                        except ImportError:
                            pass

                    if reader is not None:
                        paras = []
                        for page in reader.pages:
                            text = page.extract_text()
                            if text:
                                text = text.replace('\x00', '')
                                # Genuine paragraphs delimited by double newlines or substantial line breaks
                                page_paras = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
                                paras.extend(page_paras)
                        self.source_paragraphs = paras
                        self.source_full_text = "\n\n".join(paras)
                    else:
                        self._error("Cannot load .pdf source (neither PyMuPDF, pypdf, nor PyPDF2 is installed). Please install pymupdf or pypdf.")
                except Exception as e:
                    self._error(f"Failed to load .pdf source: {e}")
        elif ext == '.docx':
            if docx is not None:
                try:
                    doc = docx.Document(self.source_path)
                    self.source_paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
                    self.source_full_text = "\n\n".join(self.source_paragraphs)
                except Exception as e:
                    self._error(f"Failed to load .docx source: {e}")
            else:
                # Zero-dependency XML fallback for .docx
                import zipfile
                import xml.etree.ElementTree as ET
                try:
                    with zipfile.ZipFile(self.source_path) as z:
                        tree = ET.fromstring(z.read('word/document.xml'))
                    paras = []
                    for p in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                        texts = [node.text for node in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t') if node.text]
                        if texts:
                            paras.append(''.join(texts))
                    self.source_paragraphs = [p.strip() for p in paras if p.strip()]
                    self.source_full_text = "\n\n".join(self.source_paragraphs)
                except Exception as e:
                    self._error(f"Failed to load .docx source via XML fallback: {e}")
        else:
            # Text / Markdown / Plain formats: Split on blank lines for genuine paragraphs
            try:
                with open(self.source_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    paras = [p.strip() for p in re.split(r'\n\s*\n', content) if p.strip()]
                    self.source_paragraphs = paras
                    self.source_full_text = "\n\n".join(paras)
            except Exception as e:
                self._error(f"Failed to load source text: {e}")

        self.result.source_path = self.source_path
        self.result.source_paragraphs = len(self.source_paragraphs)
        self._info(f"Loaded primary source: {os.path.basename(self.source_path)} ({len(self.source_paragraphs)} paragraphs, {len(self.source_full_text):,} chars)")

    # ── helpers ──

    def _error(self, msg: str):
        self.result.errors.append(msg)

    def _warn(self, msg: str):
        self.result.warnings.append(msg)

    def _info(self, msg: str):
        self.result.info.append(msg)

    def _find_nearest_heading_above(self, line_num: int) -> Optional[str]:
        """Return the nearest markdown heading text above *line_num* (1-indexed)."""
        for i in range(line_num - 2, -1, -1):
            if 0 <= i < len(self.lines) and self.lines[i].strip().startswith('#'):
                return self.lines[i].strip()
        return None

    # ── Phase 0: Structural Parse ──

    def parse_sections(self):
        """Extract heading-body pairs from the markdown text with hierarchy preservation."""
        heading_re = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)
        matches = list(heading_re.finditer(self.full_text))

        for i, m in enumerate(matches):
            current_level = len(m.group(1))
            body_start = m.end()
            # Hierarchical boundary: body continues until next heading of level <= current_level
            body_end = len(self.full_text)
            for j in range(i + 1, len(matches)):
                next_level = len(matches[j].group(1))
                if next_level <= current_level:
                    body_end = matches[j].start()
                    break

            body = self.full_text[body_start:body_end].strip()
            # Strip markdown formatting artifacts for word count
            clean_body = re.sub(r'[|#*\-_>`~\[\]\(\)]', ' ', body)
            word_count = len(clean_body.split())
            line_num = self.full_text[:m.start()].count('\n') + 1

            self.sections.append(ParsedSection(
                level=current_level,
                title=m.group(2).strip(),
                body=body,
                line=line_num,
                word_count=word_count,
            ))

    def detect_language(self) -> str:
        """Z6 fix: Content-based heuristic language detection."""
        detected = detect_text_language(self.full_text)
        self.result.detected_language = detected
        self._info(f"Detected language: {detected}")
        return detected

    # ── Phase 1: Payload & Core Sections ──

    def validate_payload(self):
        """Minimum payload check."""
        if self.result.lines < MIN_PAYLOAD_LINES or self.result.chars < MIN_PAYLOAD_CHARS:
            self._error(
                f"Payload Too Small: {self.result.lines} lines / {self.result.chars:,} chars. "
                f"Minimum: {MIN_PAYLOAD_LINES} lines / {MIN_PAYLOAD_CHARS:,} chars."
            )

    def validate_core_sections(self):
        """Z1 fix: Verify 5 core sections exist AS HEADINGS with substantive body."""
        for sec_def in CORE_SECTIONS:
            pattern = sec_def['pattern']
            min_words = sec_def.get('min_words', MIN_SECTION_WORDS)

            # Search in parsed headings
            found_section: Optional[ParsedSection] = None
            for sec in self.sections:
                if re.search(pattern, sec.title, re.IGNORECASE):
                    found_section = sec
                    break

            if found_section is None:
                # Fallback: present anywhere in text but not as heading
                if re.search(pattern, self.full_text, re.IGNORECASE):
                    self._warn(
                        f"'{sec_def['name_en']}' found in body text but NOT as a Markdown heading. "
                        f"Use '## [{sec_def['name_en']}]' for reliable validation."
                    )
                    if self.strict:
                        self._error(f"Missing Core Section Heading: '{sec_def['name_tr']} / {sec_def['name_en']}'")
                else:
                    self._error(f"Missing Core Section: '{sec_def['name_tr']} / {sec_def['name_en']}'")
                continue

            # Z1: Verify substantive body (not hollow)
            if found_section.word_count < min_words:
                self._error(
                    f"Hollow Section: '{sec_def['name_en']}' contains only "
                    f"{found_section.word_count} words (minimum: {min_words}). "
                    f"A section title without substantive analysis is not a valid audit component."
                )

        # Surgeon Checklist: actionable items check
        surgeon_pattern = CORE_SECTIONS[4]['pattern']
        for sec in self.sections:
            if re.search(surgeon_pattern, sec.title, re.IGNORECASE):
                actionable_re = re.compile(
                    r'(?:\[[\s_xX✓✗]?\]|☐|☑|✅|❌|\|.*?(?:Check|Action|Verify|Doğrulama|Denetim|Kontrol).*?\|)',
                    re.IGNORECASE
                )
                if not actionable_re.search(sec.body):
                    self._error(
                        "Surgeon Checklist lacks actionable items "
                        "(expected: '☐', '[ ]', '✅', or structured action table)."
                    )
                break

    # ── Phase 2: Triage & Layer Detection ──

    def validate_triage(self):
        """Z2 fix: Parse triage BODY (not heading) for active layers with robust discrimination."""
        triage_heading_re = re.compile(
            r'(?:EP[İI]STEMOLOJ[İI]K\s+TR[İI]YAJ|EPISTEMIC\s+TRIAGE)',
            re.IGNORECASE
        )

        # Find triage section from parsed sections
        for sec in self.sections:
            if triage_heading_re.search(sec.title):
                self.triage_body = sec.body  # Z2: body, not title
                break

        if self.triage_body is None:
            return

        active_block = False
        passive_block = False
        explicitly_active: Set[str] = set()
        explicitly_passive: Set[str] = set()
        conflict_warned: Set[str] = set()

        for line in self.triage_body.split('\n'):
            line_stripped = line.strip()
            if not line_stripped:
                continue

            if re.search(r'(?:aktif|active|d[aâ]hil)(?:\s+\w+)?\s+(?:katman|layer)', line_stripped, re.IGNORECASE):
                active_block = True
                passive_block = False
                continue
            elif re.search(r'(?:pasif|passive|excluded|d[ıi][şs]lanan)(?:\s+\w+)?\s+(?:katman|layer)', line_stripped, re.IGNORECASE):
                active_block = False
                passive_block = True
                continue
            elif line_stripped.startswith('#'):
                # Unrelated subheading in triage resets inherited block state
                active_block = False
                passive_block = False
                continue

            has_passive_marker = bool(PASSIVE_MARKERS.search(line_stripped))
            has_active_marker = bool(ACTIVE_MARKERS.search(line_stripped))
            line_passive = has_passive_marker or (passive_block and not has_active_marker)
            line_active = has_active_marker or (active_block and not has_passive_marker)

            # Match both K1..K10 and "Layer 10" / "Katman 10" without letter K
            explicit_layer_match = re.search(r'\b(?:K|(?:Katman|Layer)\s*)(10|[1-9])\b', line_stripped, re.IGNORECASE)
            explicit_layer = f"K{explicit_layer_match.group(1)}" if explicit_layer_match else None

            for layer_id, triggers in LAYER_TRIGGERS.items():
                if explicit_layer and layer_id != explicit_layer:
                    # Do not let incidental words in the explanation of another layer remove/add this layer!
                    continue
                if any(re.search(trigger, line_stripped, re.IGNORECASE) for trigger in triggers):
                    if line_passive and not has_active_marker:
                        explicitly_passive.add(layer_id)
                        if layer_id in explicitly_active:
                            if layer_id not in conflict_warned:
                                self._warn(
                                    f"[WARN: TRIAGE CONFLICT] Layer {layer_id} is marked both ACTIVE and EXCLUDED "
                                    f"in Triage; keeping {layer_id} active for artifact checks."
                                )
                                conflict_warned.add(layer_id)
                        elif layer_id in self.active_layers:
                            self.active_layers.remove(layer_id)
                    elif line_active:
                        explicitly_active.add(layer_id)
                        if layer_id in explicitly_passive and layer_id not in conflict_warned:
                            self._warn(
                                f"[WARN: TRIAGE CONFLICT] Layer {layer_id} is marked both EXCLUDED and ACTIVE "
                                f"in Triage; keeping {layer_id} active for artifact checks."
                            )
                            conflict_warned.add(layer_id)
                        self.active_layers.add(layer_id)

        self.result.active_layers = sorted(self.active_layers)
        self._info(f"Active layers: {', '.join(self.result.active_layers) or 'none detected'}")

    def validate_layer_artifacts(self):
        """Z4 fix: For active layers with known requirements, verify artifacts."""
        for layer_id in self.active_layers:
            if layer_id not in LAYER_ARTIFACTS:
                continue

            layer_def = LAYER_ARTIFACTS[layer_id]
            marker_found = any(
                re.search(mp, self.full_text, re.IGNORECASE)
                for mp in layer_def['markers']
            )

            if not marker_found:
                msg = (
                    f"Layer {layer_id} ({layer_def['name']}) is active in triage "
                    f"but no {layer_def['desc']} found in report."
                )
                self._error(msg) if self.strict else self._warn(msg)

            # K8: require claim-source table
            if layer_def.get('requires_table'):
                table_found = any(
                    re.search(tp, self.full_text, re.IGNORECASE)
                    for tp in layer_def['table_patterns']
                )
                if not table_found:
                    self._error(
                        f"Layer {layer_id} is active but required Claim-Source Audit Matrix "
                        f"(table with Thesis/Claim | Primary Source columns) not found!"
                    )
                else:
                    table_rows = re.findall(r'^\|(.+)\|$', self.full_text, re.MULTILINE)
                    has_wide_table = any(
                        len([c for c in row.split('|') if c.strip()]) >= 3
                        for row in table_rows
                    )
                    if not has_wide_table:
                        self._warn(
                            "Claim-Source table found but has fewer than 3 data columns. "
                            "Expected: | Thesis/Claim | Primary Source | Source Status | Verdict |"
                        )

        # L4: Quantitative / Statistical depth guard when K4 is active
        if 'K4' in self.active_layers:
            audit_body = self.full_text
            if self.triage_body:
                audit_body = audit_body.replace(self.triage_body, '')
            audit_body_no_code = re.sub(r'```[\s\S]*?```', '', audit_body)

            quant_metric_re = re.compile(
                r'(?:\b(?:N|n)\s*[=<>≥≤~]\s*\d|'
                r'\b(?:OR|RR|HR|SMD|AUC|BF)\s*[=<>≈~:]\s*[-−+]?\d|'
                r'\bp\s*[<>≤≥=]\s*0?\.\d+|'
                r'\b(?:g|d|β)\s*=\s*[-−+]?\d+|'
                r'\b(?:I2|I²|R2|R²)\s*=\s*\d|'
                r'\b95%\s*(?:CI|GA)\b|'
                r'\b(?:CI|GA)\s*\[|'
                r'\d+(?:[.,]\d+)?\s*%|%\d+(?:[.,]\d+)?)',
                re.IGNORECASE,
            )
            bayes_directional_re = re.compile(r'(?:P\s*\([^)]+\)|[↑↓⇑⇓▲▼])')

            body_metrics = quant_metric_re.findall(audit_body_no_code)
            source_metrics = quant_metric_re.findall(self.source_full_text) if self.source_full_text else []

            if self.source_full_text and len(source_metrics) >= 3 and len(body_metrics) == 0:
                msg = (
                    "[WARN: SHALLOW K4 AUDIT] Layer K4 (Quantitative/Statistics) is active on a quantitative source, "
                    "but the audit body extracts zero concrete sample sizes or statistical metrics "
                    "(e.g., N=, p=, OR=, g/d=, CI, %)."
                )
                self._error(msg) if self.strict else self._warn(msg)
            elif not self.source_full_text and len(body_metrics) == 0 and not bayes_directional_re.search(audit_body_no_code):
                msg = (
                    "[WARN: SHALLOW K4 AUDIT] Layer K4 is active, but the audit body contains neither "
                    "quantitative statistical metrics nor formal/directional Bayesian updates."
                )
                self._error(msg) if self.strict else self._warn(msg)

    # ── Phase 3: Rhetorical Hygiene ──

    def scan_rhetoric(self):
        """Z3/Z4/Z5 fix: Expanded, per-line rhetorical scanning with proper scope."""
        scan_langs = {'tr', 'en'}
        lang = self.result.detected_language
        if lang in FORBIDDEN_TERMS:
            scan_langs.add(lang)

        all_terms = []
        for sl in scan_langs:
            for term_name, pattern in FORBIDDEN_TERMS.get(sl, []):
                all_terms.append((term_name, pattern, sl))

        in_code_block = False

        for idx, line in enumerate(self.lines, 1):
            stripped = line.strip()

            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            # Z3 fix: Per-line didactic context check
            if "|" in line:
                nearest_heading = self._find_nearest_heading_above(idx)
                if nearest_heading and re.search(
                    r'(?:Yasak\s+[İI]fade|Safsata|Forbidden|Fallacy|Didaktik|Didactic|Örnek|Example|Tenkit|Criticism|Hüküm|Verdict)',
                    nearest_heading, re.IGNORECASE
                ):
                    continue

            for term_name, pattern, term_lang in all_terms:
                if re.search(pattern, line, re.IGNORECASE):
                    self._warn(
                        f"Line {idx} [{term_lang.upper()}]: Forbidden dogmatic term "
                        f"'{term_name}' (Snippet: {stripped[:70]})"
                    )

        # Anti-Translationese & Mechanical Bureaucratic Stacking (Turkish)
        if lang == 'tr':
            calques = [
                (r'\btarafından\s+(?:gerçekleştiril|icra\s+edil|yapıl)', 'tarafından yapılmak (robotic passive calque)'),
                (r'\bşeklinde\s+(?:mütalaa\s+edil|ifade\s+edil|ortaya\s+konul)', 'şeklinde mütalaa edilmek (bureaucratic jargon)'),
                (r'\bbağlamında\s+ele\s+alındığında\b', 'bağlamında ele alındığında (filler phrase)'),
                (r'\bbir\s+şekilde\b', 'bir şekilde (vague filler)'),
                (r'\b\w+(?:ilmektedir|ulmaktadır|inmektedir|ünmektedir)\b', 'stacked passive verb ending')
            ]
            calque_counts = 0
            calque_samples = []
            for pat, desc in calques:
                matches = re.findall(pat, self.full_text, re.IGNORECASE)
                if matches:
                    calque_counts += len(matches)
                    calque_samples.append(f"{desc} (x{len(matches)})")
            if calque_counts > 25:
                self._warn(
                    f"[WARN: MECHANICAL TRANSLATIONESE] High concentration of robotic passive/bureaucratic calques "
                    f"({calque_counts} instances detected: {', '.join(calque_samples[:3])}). "
                    f"CRUCIBLE V7 mandates active, fluent academic Turkish over mechanical translations."
                )

    # ── Phase 4: Grounded Source Verification (v7.4) ──

    def validate_source_grounding(self):
        """CRUCIBLE v7.4: Grounded Verification against primary source document.
        Ensures zero-hallucination of primary source artifacts and verifies quoted anchors."""
        if not self.source_path:
            self._info("Source grounding check skipped (no --source provided; running in unanchored mode).")
            return
        if not self.source_paragraphs or not self.source_full_text.strip():
            source_name = os.path.basename(self.source_path)
            if not any("Failed to load" in e or "Cannot load" in e for e in self.result.errors):
                self._error(
                    f"[FAIL: EMPTY PRIMARY SOURCE] Primary source '{source_name}' yielded 0 readable paragraphs "
                    f"(likely a scanned/image-only PDF lacking OCR text)."
                )
            return

        # 0. Substrate Parity Gate (CRUCIBLE Universal Law)
        source_lang = detect_text_language(self.source_full_text)
        report_lang = self.result.detected_language
        self.result.source_language = source_lang

        if source_lang != report_lang:
            parent_declared = False
            declared_parent_path = None
            parent_match = re.search(
                r'(?i)\*\*(?:Primary\s+Audit(?:\s+Reference)?|Birincil\s+Denetim(?:\s+Referans[ıi])?|Parent\s+Audit)\s*:\*\*\s*(?:`?\[?([^`\n\r\]]+)\]?`?)',
                self.full_text
            )
            if parent_match:
                parent_declared = True
                declared_parent_path = parent_match.group(1).strip()

            if self.allow_localized:
                self.result.substrate_parity = True
                self._info(f"Substrate Parity: Localized transfer authorized via --allow-localized ({source_lang.upper()} ➔ {report_lang.upper()}).")
            elif self.parent_audit:
                self.result.substrate_parity = True
                self._info(f"Substrate Parity: Verified two-stage localized transfer with parent audit: {os.path.basename(self.parent_audit)} ({source_lang.upper()} ➔ {report_lang.upper()}).")
            elif parent_declared:
                self.result.substrate_parity = True
                self._info(f"Substrate Parity: Verified two-stage localized transfer with declared parent audit: '{declared_parent_path}' ({source_lang.upper()} ➔ {report_lang.upper()}).")
            else:
                self.result.substrate_parity = False
                self._error(
                    f"[FAIL: SUBSTRATE PARITY VIOLATION] Primary source language is '{source_lang.upper()}', "
                    f"but report language is '{report_lang.upper()}'. CRUCIBLE Universal Law mandates executing the primary audit "
                    f"in the native substrate language of the source ({source_lang.upper()}) to prevent translationese artifacts "
                    f"and tokenization loss. To generate a localized report in '{report_lang.upper()}', you must first complete "
                    f"the primary audit in '{source_lang.upper()}' and reference it via '**Primary Audit:** <path>' or use '--allow-localized'."
                )

        source_dehyphen = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', self.source_full_text)
        source_lower = tr_lower(source_dehyphen)
        source_norm_translit = tr_lower(normalize_scholarly_transliteration(source_dehyphen))
        source_name = os.path.basename(self.source_path)
        external_marker_re = re.compile(
            r'\[\s*(?:DIŞ\s+KAYNAK|EXTERNAL\s+SOURCE|DIŞ\s+L[İI]TERATÜR|EXTERNAL)\b',
            re.IGNORECASE
        )

        # 1. Parse and verify Claim-Source Audit Matrix (K8 table)
        # Process line-by-line; only enter matrix mode on genuine markdown table headers (followed by |---| separator)
        in_matrix = False
        matrix_rows = []
        report_lines = self.full_text.splitlines()
        md_sep_re = re.compile(r'^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$')

        for idx, line in enumerate(report_lines):
            line_s = line.strip()
            # If not a table row or if a section heading, terminate matrix context
            if not line_s.startswith('|') or line_s.startswith('#'):
                in_matrix = False
                continue

            cols = [c.strip() for c in line_s.strip('|').split('|')]
            if len(cols) < 3:
                continue

            # Header check (requires next line to be a valid markdown separator row)
            if not in_matrix:
                has_claim_col = any(re.search(r'(?:Tez|İddia|Thesis|Claim)', c, re.IGNORECASE) for c in cols)
                has_source_col = any(re.search(r'(?:Kaynak|Source)', c, re.IGNORECASE) for c in cols)
                next_is_sep = (idx + 1 < len(report_lines)) and bool(md_sep_re.match(report_lines[idx + 1].strip()))
                if has_claim_col and has_source_col and next_is_sep:
                    in_matrix = True
                continue

            if md_sep_re.match(line_s) or re.match(r'^[\s:\-]+$', cols[0]):
                continue
            matrix_rows.append(cols)

        stop_words = {
            'yazıtı', 'yazıt', 'kitabesi', 'kitabe', 'grubu', 'parşömeni', 'fragmanı',
            'fragmanları', 'belgesi', 'belgeleri', 'mektubu', 'mektupları', 'arşivi',
            'serisi', 'parçası', 'parçaları', 'nüshası', 'yazması', 'mushafı', 'sikkeleri',
            'sikkesi', 'dinarı', 'dirhemi', 'yazısı', 'metni', 'metinleri', 'örneği',
            'ölçümü', 'tarihli', 'tarihi', 'bölümü', 'erken', 'dönem', 'hicri', 'miladi',
            've', 'ile', 'veya', 'and', 'with', 'from', 'group', 'dated',
            'inscription', 'manuscript', 'fragment', 'document', 'archive', 'series',
            'coin', 'coins', 'text', 'texts', 'codex', 'palimpsest', 'source', 'primary',
            'tablo', 'özet', 'bölüm', 'kısım', 'çizelge', 'şekil', 'figür', 'ek',
            'table', 'abstract', 'section', 'part', 'figure', 'appendix',
            # Latin / Romance / German academic stopwords
            'et', 'in', 'de', 'ad', 'ex', 'per', 'cum', 'ab', 'non', 'und', 'der', 'die',
            'das', 'des', 'dem', 'den', 'von', 'zu', 'mit', 'auf', 'für', 'le', 'la',
            'les', 'du', 'un', 'une', 'pour', 'sur', 'dans', 'par'
        }

        for cols in matrix_rows:
            source_col = cols[1] if len(cols) > 1 else ""
            if not source_col:
                continue

            # Check if explicitly exempted as external comparison (checks source col, claim col, or status/type col)
            is_external = (
                bool(external_marker_re.search(source_col))
                or bool(external_marker_re.search(cols[0]))
                or (len(cols) > 2 and bool(external_marker_re.search(cols[2])))
            )
            if is_external:
                self._info(f"External literature artifact exempted: '{source_col[:45]}'")
                continue

            clean_source = re.sub(r'`?\[P:[^\]]+\]`?', '', source_col)
            clean_source = re.sub(r'\[\s*(?:Sayfa|sayfa|p\.|pp\.|s\.|ss\.)\s*\d+(?:[-–—]\d+)?\s*\]', '', clean_source, flags=re.IGNORECASE)
            clean_source = re.sub(r'[*_`]', '', clean_source)
            clean_source = re.sub(r'\b(?:P:)?\d+\s*\]', '', clean_source)
            clean_source = re.sub(r'\[\s*(?:P:)?\d+\b', '', clean_source)
            sub_artifacts = [s.strip() for s in re.split(r'[,;]|\bve\b|\band\b', clean_source) if s.strip()]

            for artifact in sub_artifacts:
                artifact_clean = re.sub(r'\(.*?\)', '', artifact).strip()
                tokens = [t.strip('().,;:"\'') for t in artifact_clean.split()]
                candidate_tokens = [
                    t for t in tokens
                    if len(t) >= 3 and tr_lower(t) not in stop_words and not re.match(r'^[0-9\-/]+$', t)
                ]

                if not candidate_tokens:
                    continue

                found = False
                art_lower = tr_lower(artifact_clean)
                art_translit = tr_lower(normalize_scholarly_transliteration(artifact_clean))

                if len(art_lower) <= 40 and (art_lower in source_lower or art_translit in source_norm_translit):
                    found = True
                else:
                    matching_tokens = []
                    for tok in candidate_tokens:
                        tok_lower = tr_lower(tok)
                        tok_translit = tr_lower(normalize_scholarly_transliteration(tok))
                        tok_re = rf'(?<![{_TR_ALPHA}]){re.escape(tok_lower)}(?![{_TR_ALPHA}])'
                        tok_translit_re = rf'(?<![{_TR_ALPHA}]){re.escape(tok_translit)}(?![{_TR_ALPHA}])'
                        if (
                            re.search(tok_re, source_lower)
                            or (tok_translit and re.search(tok_translit_re, source_norm_translit))
                            or (tok_translit and tok_translit in source_norm_translit)
                        ):
                            matching_tokens.append(tok)

                    # Multi-token AND logic threshold to prevent phantom single-word leakage
                    if len(candidate_tokens) <= 2:
                        found = (len(matching_tokens) == len(candidate_tokens))
                    else:
                        found = (len(matching_tokens) / len(candidate_tokens) >= 0.70)

                if not found:
                    self._error(
                        f"[FAIL: UNGROUNDED ARTIFACT] Primary source artifact '{artifact}' "
                        f"(in matrix: '{source_col[:50]}') was NOT found in source document '{source_name}'. "
                        f"If this is an external comparison, prefix with '[DIŞ KAYNAK]' or '[EXTERNAL]'."
                    )

        # 2. Check Paragraph Citations [P:xxxx] (including ranges [P:xxxx-yyyy] and multi-refs [P:x, P:y])
        max_para = len(self.source_paragraphs)
        for pm in re.finditer(r'\[P:([^\]]+)\]', self.full_text):
            raw_spec = pm.group(1)
            for token in re.split(r'[,;]', raw_spec):
                tok = token.strip()
                range_m = re.match(r'^(?:P:)?(\d+)\s*[-–—]\s*(?:P:)?(\d+)$', tok)
                single_m = re.match(r'^(?:P:)?(\d+)$', tok)
                if range_m:
                    p_start, p_end = int(range_m.group(1)), int(range_m.group(2))
                    if p_start > p_end or (max_para > 0 and (p_start <= 0 or p_end > max_para)):
                        self._error(
                            f"[FAIL: INVALID PARAGRAPH INDEX] Range citation [P:{raw_spec.strip()}] "
                            f"is reversed or exceeds source paragraph count ({max_para}) of '{source_name}'."
                        )
                elif single_m:
                    p_idx = int(single_m.group(1))
                    if max_para > 0 and (p_idx > max_para or p_idx <= 0):
                        self._error(
                            f"[FAIL: INVALID PARAGRAPH INDEX] Citation [P:{p_idx}] exceeds source paragraph count ({max_para}) of '{source_name}'."
                        )

        # 3. Check Verbatim Quotes attached to [P:xxxx] (supports backticks, bold/italic wrappers, ranges, blockquotes)
        source_normalized = unicodedata.normalize('NFKD', re.sub(r'\s+', ' ', source_lower))
        quote_specs = [
            # (pattern, p_start_grp, p_end_grp, quote_grp, strip_fallback_markers)
            (r'`?\[P:(\d+)(?:\s*[-–—]\s*(?:P:)?(\d+))?\]`?(?:\s*[:\-–—]|\s)*[\*_`\s]*["“]([^"”]{15,600})["”]', 1, 2, 3, False),
            (r'["“]([^"”]{15,600})["”][\*_`]*[\s\(\[]*`?\[P:(\d+)(?:\s*[-–—]\s*(?:P:)?(\d+))?\]`?', 2, 3, 1, False),
            (r'>\s*`?\[P:(\d+)(?:\s*[-–—]\s*(?:P:)?(\d+))?\]`?(?:\s*[:\-–—]|\s)*[\*_`\s]*["“]?([^"”\n\r]{15,600})["”]?', 1, 2, 3, True),
            (r'>\s*[\*_`]*["“]([^"”\n\r]{15,600})["”][\*_`]*[\s\(\[]*`?\[P:(\d+)(?:\s*[-–—]\s*(?:P:)?(\d+))?\]`?', 2, 3, 1, False),
        ]

        verified_quotes = set()
        for q_regex, ps_grp, pe_grp, q_grp, strip_markers in quote_specs:
            for qm in re.finditer(q_regex, self.full_text):
                p_start = int(qm.group(ps_grp))
                p_end = int(qm.group(pe_grp)) if qm.group(pe_grp) else p_start
                if p_start > p_end:
                    p_start, p_end = p_end, p_start

                quoted_str = qm.group(q_grp).strip()
                if strip_markers:
                    quoted_str = quoted_str.strip('*_` ').strip()
                if len(quoted_str) < 15:
                    continue

                norm_quote = unicodedata.normalize('NFKD', tr_lower(re.sub(r'\s+', ' ', quoted_str)))

                quote_key = (p_start, p_end, norm_quote)
                if quote_key in verified_quotes:
                    continue
                verified_quotes.add(quote_key)

                found_in_source = (norm_quote in source_normalized)
                if not found_in_source:
                    # Fallback with whitespace/soft-hyphen collapse (tolerates PDF line-wrap word splits like 'dev letlerine')
                    q_compact = re.sub(r'[\s\xad]+', '', norm_quote)
                    s_compact = re.sub(r'[\s\xad]+', '', source_normalized)
                    if len(q_compact) >= 15 and q_compact in s_compact:
                        found_in_source = True

                if found_in_source:
                    # Check paragraph locality: +/- 1 neighbor window around cited [p_start..p_end]
                    if 1 <= p_start <= len(self.source_paragraphs) and p_end <= len(self.source_paragraphs):
                        w_start = max(0, p_start - 2)
                        w_end = min(len(self.source_paragraphs), p_end + 1)
                        w_raw = " ".join(self.source_paragraphs[w_start:w_end])
                        w_dehyphen = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', w_raw)
                        w_text = unicodedata.normalize('NFKD', tr_lower(re.sub(r'\s+', ' ', w_dehyphen)))
                        w_compact = re.sub(r'[\s\xad]+', '', w_text)
                        q_compact = re.sub(r'[\s\xad]+', '', norm_quote)
                        if norm_quote in w_text or norm_quote[:35] in w_text or (len(q_compact) >= 15 and q_compact in w_compact):
                            self._info(f"Verified verbatim quote anchor at [P:{p_start}].")
                        else:
                            self._warn(
                                f"[WARN: PARAGRAPH DRIFT] Quote '{quoted_str[:35]}...' found in source, "
                                f"but outside declared paragraph [P:{p_start}] (checked P:{w_start+1}-P:{w_end})."
                            )
                    else:
                        self._info(f"Verified verbatim quote anchor for [P:{p_start}].")
                else:
                    self._error(
                        f"[FAIL: UNVERIFIED QUOTE] Quoted text attached to [P:{p_start}] not found in '{source_name}': "
                        f'"{quoted_str[:60]}..."'
                    )

        if len(self.result.errors) == 0:
            self.result.grounded = True
            self._info("Source Grounding Verification: 100% PASS (Zero ungrounded artifacts).")

    # ── Orchestrator ──

    def validate(self) -> LintResult:
        """Run all validation phases and return the result."""
        self.parse_sections()
        self.detect_language()
        self.validate_payload()
        self.validate_core_sections()
        self.validate_triage()
        self.validate_layer_artifacts()
        self.scan_rhetoric()
        self.validate_source_grounding()

        self.result.passed = len(self.result.errors) == 0
        return self.result

    # ── HTML Compilation ──

    def compile_html(self) -> Optional[str]:
        """Compile verified markdown to styled HTML with verification seal."""
        if markdown is None:
            raise CrucibleLintError(
                "HTML compilation requires the 'markdown' package. "
                "Install: pip install markdown"
            )

        if not self.result.passed:
            return None

        render_text = self._convert_latex_to_unicode(self.full_text)
        html_body = markdown.markdown(render_text, extensions=['tables', 'fenced_code', 'nl2br'])

        content_hash = hashlib.sha256(self.full_text.encode('utf-8')).hexdigest()[:16]
        timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        lang_code = self.result.detected_language if self.result.detected_language in ('tr', 'en', 'de', 'fr', 'es') else 'en'

        seal_html = self._build_seal_html(content_hash, timestamp, lang_code)
        styled_html = self._build_full_html(lang_code, html_body, seal_html)

        html_output_path = os.path.splitext(self.md_path)[0] + ".html"
        with open(html_output_path, 'w', encoding='utf-8') as f:
            f.write(styled_html)

        return html_output_path

    # ── LaTeX to Unicode ──

    @staticmethod
    def _convert_latex_to_unicode(text: str) -> str:
        """Convert known LaTeX patterns to Unicode.
        Z10 fix: specific patterns first, catch-all only for non-LaTeX $...$."""
        subscripts = {str(i): chr(0x2080 + i) for i in range(10)}

        # Bayes (most complex first)
        text = re.sub(
            r'\$\s*P\s*\(\s*H_([0-9])\s*(?:\\?\|)\s*E\s*\)\s*=\s*(?:\\?%|%)?'
            r'\s*([0-9.,]+)%?\s*\$',
            lambda m: 'P(H' + subscripts.get(m.group(1), m.group(1)) + '|E) = %' + m.group(2),
            text)
        text = re.sub(
            r'\$\s*P\s*\(\s*H_([0-9])\s*(?:\\?\|)\s*E\s*\)\s*\$',
            lambda m: 'P(H' + subscripts.get(m.group(1), m.group(1)) + '|E)',
            text)

        # Arrows (compound before simple)
        for pat, repl in [
            (r'\$\s*\\Uparrow\s*\\Uparrow\s*/\s*\\Downarrow\s*\\Downarrow\s*\$', '⇑⇑ / ⇓⇓'),
            (r'\$\s*\\Uparrow\s*\\Uparrow\s*\$', '⇑⇑'),
            (r'\$\s*\\Downarrow\s*\\Downarrow\s*\$', '⇓⇓'),
            (r'\$\s*\\Uparrow\s*\$', '⇑'),
            (r'\$\s*\\Downarrow\s*\$', '⇓'),
            (r'\$\s*\\rightarrow\s*\$', '→'),
            (r'\$\s*\\leftarrow\s*\$', '←'),
            (r'\$\s*\\Rightarrow\s*\$', '⇒'),
        ]:
            text = re.sub(pat, repl, text)

        # Hypothesis subscripts
        text = re.sub(r'\$H_([0-9])\$',
                      lambda m: 'H' + subscripts.get(m.group(1), m.group(1)), text)

        # Math operators
        for pat, repl in [
            (r'\$\s*\\approx\s*([0-9.,]+)\s*\$', r'≈ \1'),
            (r'\$\s*\\neq\s*\$', '≠'),
            (r'\$\s*\\leq?\s*\$', '≤'),
            (r'\$\s*\\geq?\s*\$', '≥'),
            (r'\$\s*\\pm\s*\$', '±'),
        ]:
            text = re.sub(pat, repl, text)

        text = re.sub(r'\\approx', '≈', text)
        text = re.sub(r'\\neq', '≠', text)

        # Degrees
        text = re.sub(r'\$\s*([0-9]+)\s*\^\{?\\circ\}?\s*\$', r'\1°', text)

        # Greek letters
        for g_code, g_char in {'\\alpha': 'α', '\\beta': 'β', '\\gamma': 'γ', '\\delta': 'δ',
                                '\\theta': 'θ', '\\sigma': 'σ', '\\mu': 'μ', '\\lambda': 'λ',
                                '\\pi': 'π', '\\epsilon': 'ε', '\\omega': 'ω'}.items():
            text = re.sub(r'\$\s*([+-]?)\s*' + re.escape(g_code) + r'\s*\$',
                          r'\1' + g_char, text)

        # Z10: Catch-all — ONLY $simple_text$ with NO backslashes
        text = re.sub(r'\$([a-zA-Z0-9_ -]+)\$', r'<em>\1</em>', text)

        # Remaining bare commands
        for cmd, char in [('\\rightarrow', '→'), ('\\Downarrow', '⇓'), ('\\Uparrow', '⇑')]:
            text = text.replace(cmd, char)

        return text

    # ── HTML Templates ──

    def _build_seal_html(self, content_hash: str, timestamp: str, lang_code: str = 'en') -> str:
        wc = len(self.result.warnings)
        layers_text = ', '.join(self.result.active_layers) or ('Yok / Bulunamadı' if lang_code == 'tr' else 'N/A')
        src_name = os.path.basename(self.result.source_path) if self.result.source_path else None

        if lang_code == 'tr':
            w_text = "Temiz (0 terim)" if wc == 0 else f"{wc} uyarı"
            if src_name:
                v_text = "Sıfır Hayalet Referans (Doğrulandı)" if self.result.grounded else "Zemin Doğrulama Tamamlanmadı / Kısmi"
                ground_box = f"<div><strong>Zemin Kaynak (Ground Truth):</strong> <code>{src_name}</code> ({self.result.source_paragraphs} paragraf)</div><div><strong>Zemin Doğrulama:</strong> {v_text}</div>"
            else:
                ground_box = "<div><strong>Zemin Doğrulama:</strong> Çıpasız Mod (Kaynak belirtilmedi)</div>"
            return f"""
    <div style="background:#0f172a;color:#f8fafc;border:2px solid #10b981;border-radius:8px;padding:18px 24px;margin-bottom:35px;box-shadow:0 4px 6px -1px rgba(0,0,0,.12)">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:10px;margin-bottom:12px;flex-wrap:wrap;gap:10px">
            <span style="font-weight:700;color:#34d399;font-size:1.1em;letter-spacing:.5px">🛡️ MAYIN TARLASI V7.4 — METNE DAYALI DETERMINİSTİK DOĞRULAMA MÜHRÜ</span>
            <span style="background:#059669;color:#fff;padding:4px 12px;border-radius:4px;font-weight:700;font-size:.9em">[PASS] ANAYASAL UYUMLULUK ONAYLANDI (V7.4 METNE DAYALI)</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;font-size:.9em;color:#cbd5e1">
            <div><strong>Doğrulayıcı:</strong> <code>crucible_linter.py v7.4</code></div>
            <div><strong>Yük (Payload):</strong> {self.result.lines} satır | {self.result.chars:,} karakter</div>
            <div><strong>Retorik Hijyen:</strong> {w_text}</div>
            <div><strong>Aktif Katmanlar:</strong> {layers_text}</div>
            {ground_box}
            <div><strong>İçerik Özeti (SHA-256):</strong> <code>sha256:{content_hash}</code></div>
            <div><strong>Doğrulama Zamanı:</strong> {timestamp}</div>
        </div>
        <div style="margin-top:10px;font-size:.82em;color:#94a3b8;border-top:1px dashed #334155;padding-top:8px">
            Deterministik Doğrulama Damgası (v7.4) — Başlık analizi, anayasal regex süzgeci ve zemin metin çapraz doğrulamasıyla onaylanmış Markdown metninden derlenmiştir. Doğrulanmamış taslaklar bu mührü taşıyamaz.
        </div>
    </div>"""

        w_text = "Clean (0 terms)" if wc == 0 else f"{wc} warning(s)"
        if src_name:
            v_text = "Zero Phantom References (Verified)" if self.result.grounded else "Grounding Incomplete / Partial"
            ground_box = f"<div><strong>Ground Truth Source:</strong> <code>{src_name}</code> ({self.result.source_paragraphs} paras)</div><div><strong>Artifact Grounding:</strong> {v_text}</div>"
        else:
            ground_box = "<div><strong>Artifact Grounding:</strong> Unanchored Mode (No source provided)</div>"
        return f"""
    <div style="background:#0f172a;color:#f8fafc;border:2px solid #10b981;border-radius:8px;padding:18px 24px;margin-bottom:35px;box-shadow:0 4px 6px -1px rgba(0,0,0,.12)">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #334155;padding-bottom:10px;margin-bottom:12px;flex-wrap:wrap;gap:10px">
            <span style="font-weight:700;color:#34d399;font-size:1.1em;letter-spacing:.5px">🛡️ CRUCIBLE v7.4 — GROUNDED DETERMINISTIC VERIFICATION SEAL</span>
            <span style="background:#059669;color:#fff;padding:4px 12px;border-radius:4px;font-weight:700;font-size:.9em">[PASS] CONSTITUTIONAL COMPLIANCE (V7.4 GROUNDED)</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;font-size:.9em;color:#cbd5e1">
            <div><strong>Validator:</strong> <code>crucible_linter.py v7.4</code></div>
            <div><strong>Payload:</strong> {self.result.lines} lines | {self.result.chars:,} chars</div>
            <div><strong>Rhetorical Hygiene:</strong> {w_text}</div>
            <div><strong>Active Layers:</strong> {layers_text}</div>
            {ground_box}
            <div><strong>Content Hash:</strong> <code>sha256:{content_hash}</code></div>
            <div><strong>Verified:</strong> {timestamp}</div>
        </div>
        <div style="margin-top:10px;font-size:.82em;color:#94a3b8;border-top:1px dashed #334155;padding-top:8px">
            Deterministic Verification Stamp (v7.4) — compiled from verified Markdown via structural heading analysis, regex constraints, and primary source cross-checking. Unverified drafts lack this seal.
        </div>
    </div>"""

    def _build_full_html(self, lang_code: str, html_body: str, seal_html: str) -> str:
        title_prefix = "Mayın Tarlası V7.4" if lang_code == "tr" else "CRUCIBLE v7.4"
        work_match = re.search(
            r'(?i)\*\*(?:İncelenen Eser|Subject Work|Investigated Work)\s*:\*\*\s*(.+)',
            self.full_text
        )
        if work_match:
            work_name = work_match.group(1).replace('*', '').strip()
            page_title = f"{title_prefix} — {work_name}"
        else:
            page_title = f"{title_prefix} — {os.path.basename(self.md_path)}"
        return f"""<!DOCTYPE html>
<html lang="{lang_code}">
<head>
    <meta charset="utf-8">
    <title>{page_title}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
               line-height: 1.8; max-width: 960px; margin: 40px auto; padding: 35px; color: #1e293b; background-color: #f8fafc; }}
        h1, h2, h3, h4 {{ color: #0f172a; border-bottom: 2px solid #e2e8f0; padding-bottom: 8px; margin-top: 1.6em; }}
        h1 {{ text-align: center; font-size: 2.2em; border-bottom: 3px solid #cbd5e1; padding-bottom: 15px; color: #091e42; }}
        pre {{ background: #0f172a; color: #f8fafc; padding: 18px; border-radius: 8px; overflow-x: auto;
               font-family: 'Consolas', 'Courier New', monospace; font-size: 0.9em; }}
        pre code {{ background: transparent !important; color: inherit !important; padding: 0 !important;
                    border-radius: 0 !important; font-size: inherit !important; }}
        code {{ background: #e2e8f0; color: #0f172a; padding: 2px 6px; border-radius: 4px;
                font-family: 'Consolas', 'Courier New', monospace; font-size: 0.9em; }}
        table {{ border-collapse: collapse; width: 100%; margin: 25px 0; font-size: 0.92em; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.05); }}
        th, td {{ border: 1px solid #cbd5e1; padding: 12px 14px; text-align: left; }}
        th {{ background-color: #1e293b; color: #fff; font-weight: 600; }}
        tr:nth-child(even) {{ background-color: #f1f5f9; }}
        strong {{ color: #991b1b; }}
        hr {{ border: 0; height: 1px; background: #cbd5e1; margin: 35px 0; }}
        .surgeon-card, .cerrah-card {{ background-color: #f0fdf4; border-left: 5px solid #16a34a; padding: 20px; margin: 30px 0; border-radius: 4px; }}
    </style>
    <script>window.MathJax = {{ tex: {{ inlineMath: [['$', '$'], ['\\\\(', '\\\\)']] }} }};</script>
    <script type="text/javascript" id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body>
    {seal_html}
    {html_body}
</body>
</html>"""


# ═══════════════════════════════════════════════════════════════════
# TERMINAL REPORT
# ═══════════════════════════════════════════════════════════════════

def print_report(result: LintResult):
    """Print a formatted terminal report."""
    print("=" * 72)
    print("🔍 CRUCIBLE v7.4 — GROUNDED DETERMINISTIC AUDIT & LINTER PIPELINE")
    print(f"📄 Target: {os.path.basename(result.path)}")
    print(f"📊 Lines: {result.lines} | Characters: {result.chars:,}")
    print(f"🌐 Language: {result.detected_language.upper()}")
    if result.active_layers:
        print(f"🧬 Active Layers: {', '.join(result.active_layers)}")
    if result.source_path:
        print(f"⚓ Primary Source: {os.path.basename(result.source_path)} ({result.source_paragraphs} paragraphs)")
        src_l = result.source_language.upper() if result.source_language else "N/A"
        rep_l = result.detected_language.upper()
        if result.substrate_parity:
            parity_str = f"✅ SOURCE-MATCH ({src_l})" if src_l == rep_l else f"🔄 TWO-STAGE LOCALIZED ({src_l} ➔ {rep_l})"
        else:
            parity_str = f"❌ PARITY VIOLATION ({src_l} vs {rep_l})"
        print(f"🌐 Substrate Parity: {parity_str}")
        print(f"🛡️ Grounding: {'✅ GROUNDED (Zero Phantom Artifacts)' if result.grounded else '❌ UNGROUNDED / UNVERIFIED'}")
    else:
        print("⚓ Primary Source: None (Unanchored Mode)")
    print("-" * 72)

    if result.errors:
        print(f"❌ [FAIL] {len(result.errors)} METHODOLOGICAL DEFICIENC{'Y' if len(result.errors) == 1 else 'IES'} DETECTED:")
        for err in result.errors:
            print(f"   • {err}")
    else:
        print("✅ [PASS] All Core Sections, Triage, and Layer Requirements Verified.")

    if result.warnings:
        print(f"\n⚠️  [WARNINGS] ({len(result.warnings)}):")
        for wrn in result.warnings:
            print(f"   • {wrn}")
    else:
        print("✅ [CLEAN RHETORIC] Zero dogmatic or polemical terms detected.")

    print("=" * 72)

    if not result.passed:
        print("⛔ HTML COMPILATION ABORTED. Resolve deficiencies above.")


# ═══════════════════════════════════════════════════════════════════
# CLI ENTRY POINT
# ═══════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description='CRUCIBLE v7.4 — Grounded Deterministic Epistemic Audit Linter',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python crucible_linter.py report.md
  python crucible_linter.py report.md --source document.docx
  python crucible_linter.py report.md --source document.docx --strict
  python crucible_linter.py report.md --json
  python crucible_linter.py report.md --source document.docx --json -o results.json
  python crucible_linter.py report.md --no-html
        """,
    )
    parser.add_argument('target', help='Path to the Markdown report to validate')
    parser.add_argument('--source', metavar='PATH', default=None,
                        help='Path to primary source document (.docx, .txt, .md) for ground-truth verification')
    parser.add_argument('--strict', action='store_true',
                        help='Treat layer-artifact warnings as hard errors')
    parser.add_argument('--allow-localized', action='store_true',
                        help='Allow localized report where report language differs from primary source without failing substrate parity')
    parser.add_argument('--parent-audit', metavar='PATH', default=None,
                        help='Path to source-language primary audit report proving two-stage substrate protocol')
    parser.add_argument('--json', action='store_true',
                        help='Output structured JSON results')
    parser.add_argument('-o', '--output', metavar='PATH',
                        help='Write JSON results to file (requires --json)')
    parser.add_argument('--no-html', action='store_true',
                        help='Skip HTML compilation even on PASS')
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='Suppress terminal report (use with --json)')

    args = parser.parse_args()

    try:
        linter = CrucibleLinter(
            args.target,
            source_path=args.source,
            strict=args.strict,
            allow_localized=args.allow_localized,
            parent_audit=args.parent_audit
        )
        result = linter.validate()
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)

    if not args.quiet:
        print_report(result)

    if args.json:
        json_str = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(json_str)
            if not args.quiet:
                print(f"\n📁 JSON results written to: {args.output}")
        elif args.quiet:
            print(json_str)

    if result.passed and not args.no_html:
        try:
            html_path = linter.compile_html()
            if html_path and not args.quiet:
                print(f"🎉 [SUCCESS] HTML Report Compiled: {os.path.basename(html_path)}")
        except CrucibleLintError as e:
            print(f"⚠️  {e}", file=sys.stderr)

    sys.exit(0 if result.passed else 1)


if __name__ == "__main__":
    main()
