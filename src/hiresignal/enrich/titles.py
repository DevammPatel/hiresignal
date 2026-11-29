"""Job-title classification: role family + seniority.

Ordered rules, first match wins. The order encodes precedence that naive keyword search gets wrong:

  1. hard exclusions      "Data Center Technician", "TPM, Data Engineering", "Recruiter - ML Engineers"
  2. strong role nouns    "Marketing Data Scientist" is data science, not marketing
  3. function exclusions  "Product Manager, Data Platform" is product; "Security Analyst" is not data
  4. weak data signals    "Engineering Manager, Data Platform" -> data engineering
  5. remaining tech / non-tech families

Every rule was tuned on random samples of real titles (see docs/decisions/0004-title-taxonomy.md).
"""

from __future__ import annotations

import re

DATA_AI_FAMILIES = (
    "data_engineering",
    "analytics_engineering",
    "data_science",
    "data_analysis",
    "ml_engineering",
    "ai_engineering",
    "research_science",
)

_HARD_EXCLUSIONS = [
    ("hardware_ops", r"data ?cent(?:er|re)|technician|mechanic|machinist|assembler|electrician|welder|"
                     r"warehouse associate|facilities|shift lead|key holder"),
    ("program_management", r"program manager|project manager|\btpm\b|program management|delivery manager"),
    ("people_recruiting", r"recruit|talent|sourcer|people partner|\bhr\b|human resources|people operations|"
                          r"executive researcher|talent research"),
    ("data_annotation", r"annotat|labell?er|labell?ing specialist|ai tutor|ai trainer|data contributor"),
]

_STRONG_DATA = [
    ("analytics_engineering", r"analytics engineer"),
    ("research_science", r"research scientist|research engineer|\bai researcher|\bml researcher|"
                         r"machine learning researcher"),
    ("ml_engineering", r"machine learning engineer|\bml engineer|mlops engineer|machine learning scientist|"
                       r"\bml scientist|ml infrastructure engineer|ml platform engineer"),
    ("ai_engineering", r"\bai engineer|applied ai engineer|\bllm engineer|genai engineer|\bai/ml engineer|"
                       r"\bml/ai engineer|ai software engineer|ai product engineer"),
    ("data_science", r"data scientist|decision scientist|applied scientist|statistician|economist|"
                     r"data science (?:manager|lead|director|intern)|quantitative researcher"),
    ("data_engineering", r"data engineer|data architect|etl developer|data platform engineer|"
                         r"big data engineer"),
    ("data_analysis", r"data analyst|\bbi analyst|\bbi developer|\bbi engineer|business intelligence|"
                      r"analytics (?:manager|lead|analyst|specialist|associate)|product analyst|"
                      r"marketing analyst|insights analyst|reporting analyst|data analytics"),
]

_FUNCTION_EXCLUSIONS = [
    ("sales", r"account executive|account manager|account director|sales|business development|\bsdr\b|"
              r"\bbdr\b|solutions? (?:engineer|architect|consultant)|customer engineer|pre-?sales|"
              r"partnerships?|account development|renewals"),
    ("product", r"product manager|product owner|product lead|\bpm\b|group product|product director|"
                r"head of product|product management"),
    ("marketing", r"marketing|growth marketer|content|brand|corporate communications|"
                  r"communications (?:manager|lead|specialist|director)|\bpr\b|social media|\bseo\b|"
                  r"developer (?:relations|advocate|community)|devrel|community manager|campaigns?"),
    ("risk_compliance", r"(?:security|detection|threat|fraud|crimes?|compliance|risk|aml|kyc|"
                        r"trust (?:&|and) safety|investigations?|incident) (?:analyst|specialist|investigator|"
                        r"associate|operations|readiness)|\binvestigator\b"),
    ("legal_finance", r"counsel|attorney|legal|paralegal|accountant|accounting|controller|\btax\b|treasury|"
                      r"financial analyst|fp&a|finance|payroll|audit|internal controls"),
    ("design", r"designer|design lead|ux research|user research|user experience|\bux\b|\bui\b"),
    ("customer_support", r"customer success|support (?:engineer|specialist|agent|manager)|customer support|"
                         r"technical support|tech support|implementation|onboarding|customer experience|"
                         r"\bcare\b|escalations"),
]

_WEAK_DATA = [
    ("research_science", r"\bresearcher\b|ai research|ml research|applied research|"
                         r"member of technical staff.*research|research.*member of technical staff"),
    ("ai_engineering", r"applied ai|\bllm\b|genai|gen ai|generative ai|prompt engineer|ai agent|agentic|"
                       r"\bai (?:software|platform|product|solutions|infrastructure)|forward deployed.*\bai\b|"
                       r"\bai\b.*forward deployed"),
    ("ml_engineering", r"machine learning|\bml\b|mlops|computer vision|deep learning|\bnlp\b|"
                       r"perception engineer|inference engineer|training infra"),
    ("data_science", r"data science|quant(?:itative)? analyst|actuar|product scientist"),
    ("data_engineering", r"data platform|data infrastructure|\betl\b|big data|data pipeline|data warehouse|"
                         r"database engineer|data ?ops|data integration|data reliability|streaming engineer|"
                         r"data (?:software|systems) engineer|data developer|data engineering"),
    # "Software Engineer - Graph Analytics" is software, so engineers/developers are excluded here.
    ("data_analysis", r"^(?!.*(?:software|developer|\bengineer\b(?!ing))).*(?:analytics|\bbi\b|growth analyst|"
                      r"marketplace analyst|pricing analyst|analyst, (?:data|analytics|insights))"),
]

_OTHER_FAMILIES = [
    ("hardware_engineering", r"mechanical|electrical|propulsion|avionics|structures|structural|manufacturing|"
                             r"hardware|radiation|thermal|materials|\brf\b|antenna|test engineer|quality engineer|"
                             r"reliability engineer|launch|vehicle engineer|design engineer|asic|fpga|silicon|"
                             r"\bpcb\b|optical|battery|power electronics|firmware|embedded|\bchip|process engineer|"
                             r"industrial|civil|construction|\bgnc\b|robotics engineer"),
    ("software_engineering", r"software|engineer|developer|\bsre\b|devops|programmer|architect|full[- ]?stack|"
                             r"backend|back-end|frontend|front-end|\bios\b|android|security|infrastructure|"
                             r"platform|member of technical staff|\bswe\b"),
    ("operations", r"operations|\bops\b|chief of staff|strategy|analyst|procurement|sourcing|supply chain|"
                   r"logistics|coordinator|assistant|administrator"),
]

_FAMILY_RES = [
    (fam, re.compile(p))
    for fam, p in [*_HARD_EXCLUSIONS, *_STRONG_DATA, *_FUNCTION_EXCLUSIONS, *_WEAK_DATA, *_OTHER_FAMILIES]
]

_SENIORITY_RULES: list[tuple[str, str]] = [
    ("intern", r"\bintern(ship)?\b|\bco-?op\b|apprentice|working student|werkstudent|returnship"),
    ("executive", r"\bchief\b|\bc[tdei]o\b|\bvp\b|vice president|\bsvp\b|\bevp\b|head of|general manager"),
    ("director", r"\bdirector\b"),
    ("manager", r"(?:engineering|data|analytics|science|ml|machine learning|ai|research|bi)\s+manager|"
                r"manager,?\s+(?:of\s+)?(?:data|analytics|engineering|science|ml|machine learning|ai|research|bi)|"
                r"\bmanager of\b|tech(?:nical)? lead manager|\btlm\b|\bem\b"),
    ("principal", r"\bprincipal\b|\bdistinguished\b|\bfellow\b"),
    ("staff", r"\bstaff\b(?! accountant)"),
    ("senior", r"\bsenior\b|\bsr\.?\b|\blead\b|\biii\b|\biv\b|\bl5\b|\be5\b"),
    ("junior", r"\bjunior\b|\bjr\.?\b|entry[- ]level|new grad|graduate|early career|\bassociate\b|"
               r"\b(?:engineer|analyst|scientist|developer) i\b|\bl3\b"),
]
_SENIORITY_RES = [(s, re.compile(p)) for s, p in _SENIORITY_RULES]

SENIORITY_ORDER = ["intern", "junior", "mid", "senior", "staff", "principal", "manager", "director", "executive"]


def _clean(title: str) -> str:
    t = title.lower()
    t = re.sub(r"[\(\[].*?[\)\]]", " ", t)  # drop "(Remote)", "[Contract]"
    return re.sub(r"\s+", " ", t).strip()


def role_family(title: str) -> str:
    t = _clean(title)
    for fam, rx in _FAMILY_RES:
        if rx.search(t):
            return fam
    return "other"


def seniority(title: str) -> str:
    t = _clean(title).replace("member of technical staff", "mts")  # MTS isn't the 'staff' level
    for level, rx in _SENIORITY_RES:
        if rx.search(t):
            return level
    return "mid"


def is_data_ai(family: str) -> bool:
    return family in DATA_AI_FAMILIES


_YOE = re.compile(
    r"(?P<lo>\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(?P<hi>\d{1,2})?\s*\+?\s*(?:years?|yrs?)(?:\s+of)?"
    r"(?:\s+[\w/&,-]+){0,6}?\s+(?:experience|exp\b)",
    re.IGNORECASE,
)


def years_experience_min(text: str) -> int | None:
    """Smallest 'N+ years ... experience' requirement mentioned (0-20), else None."""
    vals = []
    for m in _YOE.finditer(text or ""):
        lo = int(m.group("lo"))
        if 0 <= lo <= 20:
            vals.append(lo)
    return min(vals) if vals else None
