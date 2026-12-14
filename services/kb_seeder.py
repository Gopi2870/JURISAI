"""Idempotent starter Legal Knowledge Base seeder across core legal domains."""

from models import KnowledgeDoc, db

STARTER_KB_DOCS: list[dict[str, str]] = [
    {
        "title": "Code on Wages & Overtime Compensation Principles",
        "domain": "employment",
        "jurisdiction": "India",
        "doc_type": "statute",
        "content": (
            "Employers must pay statutory minimum wages without unauthorized deductions and "
            "compensate overtime work beyond normal working hours at twice the ordinary rate. "
            "Full and final wage settlement is due promptly after termination or resignation."
        ),
        "source_url": "https://labour.gov.in",
    },
    {
        "title": "FLSA Minimum Wage & Overtime Standards",
        "domain": "employment",
        "jurisdiction": "US",
        "doc_type": "statute",
        "content": (
            "Under the Fair Labor Standards Act (29 U.S.C. 206-207), non-exempt employees "
            "must receive at least federal or applicable state minimum wage plus 1.5x regular "
            "rate of pay for hours worked beyond 40 in a workweek."
        ),
        "source_url": "https://www.dol.gov/agencies/whd/flsa",
    },
    {
        "title": "Model Tenancy Act Deposit & Eviction Safeguards",
        "domain": "housing",
        "jurisdiction": "India",
        "doc_type": "guideline",
        "content": (
            "Residential security deposits are capped at two months' rent. Landlords cannot cut "
            "essential utilities or forcibly evict tenants without a written notice and Rent "
            "Authority order based on statutory grounds such as non-payment."
        ),
        "source_url": "https://mohua.gov.in",
    },
    {
        "title": "Tenant Quiet Enjoyment & Habitability Doctrine",
        "domain": "housing",
        "jurisdiction": "US",
        "doc_type": "guideline",
        "content": (
            "Residential leases carry an implied warranty of habitability requiring safe heat, "
            "water, and structural integrity. Self-help lockouts and retaliatory evictions for "
            "reporting code violations are unlawful across most jurisdictions."
        ),
        "source_url": "https://www.hud.gov",
    },
    {
        "title": "Consumer Protection Act Defective Goods & Refund Rules",
        "domain": "consumer",
        "jurisdiction": "India",
        "doc_type": "statute",
        "content": (
            "Under the Consumer Protection Act 2019, unfair trade practices and defective goods "
            "entitle consumers to replacement, repair, refund, and compensation through District "
            "Consumer Commissions, including e-commerce marketplace accountability."
        ),
        "source_url": "https://consumeraffairs.nic.in",
    },
    {
        "title": "Consumer Right to Cancel & Cooling-Off Protections",
        "domain": "consumer",
        "jurisdiction": "UK",
        "doc_type": "statute",
        "content": (
            "Under the Consumer Rights Act 2015 and Consumer Contracts Regulations, goods must be "
            "of satisfactory quality and fit for purpose, with a 30-day short-term right to reject "
            "faulty goods and 14-day distance-selling cancellation rights."
        ),
        "source_url": "https://www.legislation.gov.uk",
    },
    {
        "title": "Protection of Women from Domestic Violence & Maintenance Relief",
        "domain": "family",
        "jurisdiction": "India",
        "doc_type": "statute",
        "content": (
            "Victims of domestic abuse may seek protection orders, residence orders, custody relief, "
            "and monetary maintenance expeditiously before a Magistrate without waiting for formal "
            "dissolution proceedings."
        ),
        "source_url": "https://wcd.nic.in",
    },
    {
        "title": "Arrest Safeguards, Miranda / Statutory Notice & Bail Rights",
        "domain": "criminal",
        "jurisdiction": "General",
        "doc_type": "guideline",
        "content": (
            "Detained individuals have the right to be informed of the grounds of arrest, to "
            "consult legal counsel, to remain silent against self-incrimination, and to be "
            "produced promptly before a magistrate (typically within 24-48 hours)."
        ),
        "source_url": "https://www.unodc.org",
    },
    {
        "title": "Non-Refoulement & Procedural Fairness in Immigration Adjudication",
        "domain": "immigration",
        "jurisdiction": "General",
        "doc_type": "guideline",
        "content": (
            "Visa cancellations, deportation notices, and asylum claims require written reasons, "
            "opportunity to respond within statutory deadlines, and adherence to non-refoulement "
            "obligations where credible persecution risks exist."
        ),
        "source_url": "https://www.unhcr.org",
    },
    {
        "title": "Right to Equality, Non-Discrimination & Due Process Guarantees",
        "domain": "civil_rights",
        "jurisdiction": "General",
        "doc_type": "guideline",
        "content": (
            "Public authorities must act with procedural fairness, proportionality, and equal "
            "protection without arbitrary discrimination on protected grounds such as race, sex, "
            "religion, disability, or origin."
        ),
        "source_url": "https://www.ohchr.org",
    },
    {
        "title": "Commercial Contract Remedies & Breach Notice Requirements",
        "domain": "business",
        "jurisdiction": "General",
        "doc_type": "guideline",
        "content": (
            "Before terminating commercial agreements or claiming liquidated damages, parties must "
            "follow contractual cure-notice clauses, preserve delivery/invoice logs, and evaluate "
            "arbitration or mediation preconditions."
        ),
        "source_url": "https://uncitral.un.org",
    },
]


def seed_knowledge_base(added_by: str | None = None) -> dict[str, int]:
    """Insert missing starter knowledge base records idempotently by title."""
    existing_titles = {row[0] for row in db.session.query(KnowledgeDoc.title).all()}
    inserted = 0
    skipped = 0
    for item in STARTER_KB_DOCS:
        if item["title"] in existing_titles:
            skipped += 1
            continue
        db.session.add(
            KnowledgeDoc(
                title=item["title"],
                domain=item["domain"],
                jurisdiction=item["jurisdiction"],
                doc_type=item["doc_type"],
                content=item["content"],
                source_url=item.get("source_url"),
                added_by=added_by,
            )
        )
        existing_titles.add(item["title"])
        inserted += 1
    if inserted:
        db.session.commit()
    return {
        "inserted": inserted,
        "skipped": skipped,
        "total": KnowledgeDoc.query.count(),
    }
