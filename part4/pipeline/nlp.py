"""NLP-RF-1: rule-based extractor for visit notes (unstructured text -> structured risk factors).

Finds risk-factor values and coded conditions in free text and returns them with their
character span and a confidence. Rules are deliberately transparent: every extracted value
can be traced back to the exact words in the note (span_start/span_end), which is what the
data-quality and accountability rules ask for. A statistical NER model can replace this
module later behind the same interface, as a new model version in the registry.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MODEL_ID = "NLP-RF-1"


@dataclass
class Entity:
    entity_type: str             # CONDITION | RISK_FACTOR | OBSERVATION
    code_system: str             # ICD10CM | RISK_FACTOR | NONE
    code: str
    start: int
    end: int
    confidence: float
    value_numeric: float | None = None
    value_text: str | None = None
    condition_code: str | None = None


@dataclass
class Note:
    appointment_number: str | None
    patient_party_id: int | None
    visit_date: str | None
    entities: list = field(default_factory=list)


NUM = r"(\d{1,3}(?:\.\d)?)"
ICD_TO_CONDITION = {"E11": "DIABETES", "R73": "DIABETES", "I10": "CARDIOVASCULAR", "E78": "HYPERLIPIDEMIA",
                    "E66": "OBESITY"}
CONDITION_WORDS = [  # used only when a note names a condition without a code
    (r"\btype 2 diabetes\b(?!\s*\.)", "E11.9"), (r"\bprediabetes\b", "R73.03"),
    (r"\b(?:essential )?hypertension\b", "I10"), (r"\bhyperlipidemia\b", "E78.5"), (r"\bobesity\b", "E66.9")]


def _header(text, key):
    m = re.search(rf"^{key}:\s*(.+)$", text, re.M)
    return m.group(1).strip() if m else None


def extract(text: str) -> Note:
    pid = _header(text, "Patient ID")
    note = Note(_header(text, "Appointment"), int(pid) if pid and pid.isdigit() else None, _header(text, "Visit date"))
    ents = note.entities
    low = text.lower()

    def add(m, *a, **k):
        ents.append(Entity(*a, start=m.start(), end=m.end(), **k))

    # BMI / waist
    for m in re.finditer(r"\b(?:bmi|body mass index):?\s*" + NUM, low):
        add(m, "RISK_FACTOR", "RISK_FACTOR", "BMI", confidence=0.97, value_numeric=float(m.group(1)))
    for m in re.finditer(r"\bwaist(?: circumference)?:?\s*" + NUM + r"\s*cm", low):
        add(m, "RISK_FACTOR", "RISK_FACTOR", "WAIST_CM", confidence=0.95, value_numeric=float(m.group(1)))
    # blood pressure (observation only)
    for m in re.finditer(r"\bbp:?\s*(\d{2,3})/(\d{2,3})", low):
        add(m, "OBSERVATION", "LOINC", "85354-9", confidence=0.95, value_text=f"{m.group(1)}/{m.group(2)}")
    # smoking: order matters - "never/denies" before "former" before "current"
    m = re.search(r"\b(never smoker|has never smoked|denies tobacco)", low)
    if m:
        add(m, "RISK_FACTOR", "RISK_FACTOR", "SMOKING_STATUS", confidence=0.93, value_text="NEVER")
    else:
        m = re.search(r"\b(former smoker|ex-smoker|quit smoking)", low)
        if m:
            add(m, "RISK_FACTOR", "RISK_FACTOR", "SMOKING_STATUS", confidence=0.93, value_text="FORMER")
        else:
            m = re.search(r"\b(current smoker|smokes \d+ cigarettes)", low)
            if m:
                add(m, "RISK_FACTOR", "RISK_FACTOR", "SMOKING_STATUS", confidence=0.93, value_text="CURRENT")
    # physical activity, normalised to minutes per week
    pats = [(r"walks about (\d+) minutes (\d) days a week", lambda g: int(g[0]) * int(g[1]), 0.9),
            (r"exercises (\d)x/week, roughly (\d+) min", lambda g: int(g[0]) * int(g[1]), 0.9),
            (r"goes to the gym (\d) times a week for (\d+) minutes", lambda g: int(g[0]) * int(g[1]), 0.9),
            (r"~?(\d+) minutes of moderate activity per week", lambda g: int(g[0]), 0.92),
            (r"(no regular exercise|no structured physical activity)", lambda g: 0, 0.85)]
    for pat, fn, conf in pats:
        m = re.search(pat, low)
        if m:
            add(m, "RISK_FACTOR", "RISK_FACTOR", "ACTIVE_MINUTES", confidence=conf, value_numeric=float(fn(m.groups())))
            break
    # sleep hours
    m = re.search(r"(?:sleeps about|reports|sleep: ~|gets around)\s*(\d{1,2}(?:\.\d)?)\s*(?:hours|h|hrs)\b.{0,20}?(?:sleep|night)", low)
    if m:
        add(m, "RISK_FACTOR", "RISK_FACTOR", "SLEEP_HOURS", confidence=0.9, value_numeric=float(m.group(1)))
    # alcohol, drinks per week
    m = re.search(r"denies alcohol", low) or re.search(r"(?:alcohol: |about )(\d+)(?: drinks)? per week", low)
    if m:
        v = 0.0 if m.group(0).startswith("denies") else float(m.group(1))
        add(m, "RISK_FACTOR", "RISK_FACTOR", "ALCOHOL_USE", confidence=0.88, value_numeric=v)
    # family history of diabetes (with negation)
    m = re.search(r"no family history of diabetes", low)
    if m:
        add(m, "RISK_FACTOR", "RISK_FACTOR", "FAMILY_HISTORY", confidence=0.9, value_text="N", condition_code="DIABETES")
    else:
        m = re.search(r"(?:family history|fhx):[^.]*diabetes", low)
        if m:
            add(m, "RISK_FACTOR", "RISK_FACTOR", "FAMILY_HISTORY", confidence=0.9, value_text="Y", condition_code="DIABETES")
    # coded conditions in the assessment section
    seen = set()
    for m in re.finditer(r"\b([A-TV-Z]\d{2}(?:\.\d{1,4})?)\b", text):
        code = m.group(1)
        if code in seen:
            continue
        seen.add(code)
        add(m, "CONDITION", "ICD10CM", code, confidence=0.98, condition_code=ICD_TO_CONDITION.get(code[:3]))
    if not seen:                              # condition named without a code -> lower confidence
        a = low.find("assessment")
        for pat, code in CONDITION_WORDS:
            m = re.search(pat, low[a:] if a >= 0 else low)
            if m and code not in seen:
                seen.add(code)
                off = max(a, 0)
                ents.append(Entity("CONDITION", "ICD10CM", code, m.start() + off, m.end() + off, 0.75,
                                   condition_code=ICD_TO_CONDITION.get(code[:3])))
    return note
