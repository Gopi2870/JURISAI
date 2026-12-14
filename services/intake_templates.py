"""Domain-specific legal intake questionnaire templates and evidence checklists."""

import config
from utils.validators import validate_choice

INTAKE_TEMPLATES: dict[str, dict] = {
    "employment": {
        "domain": "employment",
        "label": "Employment & Labour",
        "questions": [
            "Employment type (full-time, contract, probationary) and hire date",
            "Employer actions taken (termination, unpaid wages, overtime, discrimination)",
            "Any written warnings, PIPs, or HR grievance filings",
        ],
        "recommended_evidence": ["Offer letter or employment contract", "Recent payslips", "Termination/HR notice"],
        "starter_prompt": "Employer issue involving: [role/tenure], [dates], and [wages/termination notice details].",
    },
    "family": {
        "domain": "family",
        "label": "Family Law",
        "questions": [
            "Nature of family matter (custody, maintenance, divorce, protection order)",
            "Current living arrangement and any immediate safety concerns",
            "Existing court orders or mediation agreements",
        ],
        "recommended_evidence": ["Marriage/birth certificates", "Prior court orders", "Financial support records"],
        "starter_prompt": "Family matter involving: [relationship], [dependents/custody], and [existing orders].",
    },
    "housing": {
        "domain": "housing",
        "label": "Housing & Tenancy",
        "questions": [
            "Written lease dates, monthly rent, and security deposit held",
            "Issue faced (eviction notice, deposit withholding, habitability/repairs)",
            "Dates and copies of notices sent to or received from landlord",
        ],
        "recommended_evidence": ["Signed rental agreement", "Rent/deposit receipts", "Eviction or repair notices"],
        "starter_prompt": "Tenancy dispute at [address/city] regarding [eviction/deposit/repairs] since [date].",
    },
    "criminal": {
        "domain": "criminal",
        "label": "Criminal Defense & Rights",
        "questions": [
            "Current procedural stage (arrest, bail, charge sheet, summons)",
            "Offenses alleged and court/police station location",
            "Upcoming hearing or custody dates",
        ],
        "recommended_evidence": ["FIR/charge sheet or summons", "Bail order", "Witness or alibi timeline"],
        "starter_prompt": "Criminal matter involving [summons/FIR date], [alleged offense], and [next hearing date].",
    },
    "immigration": {
        "domain": "immigration",
        "label": "Immigration & Visa",
        "questions": [
            "Current visa/immigration status and expiry date",
            "Decision or notice received (refusal, RFE, removal notice)",
            "Deadlines stated on official immigration correspondence",
        ],
        "recommended_evidence": ["Passport & visa pages", "Government refusal/RFE letter", "Sponsor/filing receipts"],
        "starter_prompt": "Immigration matter regarding [visa category], [notice date], and [appeal deadline].",
    },
    "consumer": {
        "domain": "consumer",
        "label": "Consumer Protection",
        "questions": [
            "Product or service purchased, amount paid, and transaction date",
            "Defect, misleading claim, or refund refusal experienced",
            "Merchant responses to written complaint or chargeback",
        ],
        "recommended_evidence": ["Invoice/receipt", "Warranty terms", "Written refund complaint emails"],
        "starter_prompt": "Consumer dispute against [merchant] for [product/service] purchased on [date] for [amount].",
    },
    "civil_rights": {
        "domain": "civil_rights",
        "label": "Civil Rights & Public Law",
        "questions": [
            "Government body or institution involved",
            "Protected right or equal-treatment issue affected",
            "Dates of incidents and any administrative appeals filed",
        ],
        "recommended_evidence": ["Official decisions/letters", "Incident timeline", "Witness statements"],
        "starter_prompt": "Civil rights concern involving [authority/institution] on [date] regarding [issue].",
    },
    "business": {
        "domain": "business",
        "label": "Business & Commercial Contracts",
        "questions": [
            "Contractual parties, agreement date, and governing law clause",
            "Breach alleged (non-payment, IP, SLA breach, termination)",
            "Notice/cure period steps already taken",
        ],
        "recommended_evidence": ["Executed contract", "Unpaid invoices/SOW", "Breach/cure notices"],
        "starter_prompt": "Commercial contract dispute with [counterparty] under [agreement dated X] involving [breach].",
    },
    "other": {
        "domain": "other",
        "label": "General Legal Matter",
        "questions": [
            "Parties involved and jurisdiction",
            "Key timeline of events",
            "Desired legal outcome or deadline",
        ],
        "recommended_evidence": ["Relevant contracts or letters", "Timeline notes"],
        "starter_prompt": "Legal issue involving [parties], [key dates], and [requested relief].",
    },
}


def list_intake_templates() -> list[dict]:
    """Return intake templates ordered by ``config.LEGAL_DOMAINS``."""
    return [INTAKE_TEMPLATES[d] for d in config.LEGAL_DOMAINS if d in INTAKE_TEMPLATES]


def get_intake_template(domain: str) -> dict:
    """Validate *domain* and return its structured intake template."""
    norm = validate_choice(domain, config.LEGAL_DOMAINS, "domain")
    return INTAKE_TEMPLATES[norm]
