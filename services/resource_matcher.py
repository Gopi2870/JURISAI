"""Legal Aid Directory and case-to-resource matching service."""

LEGAL_AID_DIRECTORY: list[dict] = [
    {
        "id": "nalsa-in",
        "name": "National Legal Services Authority (NALSA)",
        "jurisdictions": ["India"],
        "domains": ["employment", "family", "housing", "criminal", "consumer", "civil_rights"],
        "service_type": "free_legal_aid",
        "url": "https://nalsa.gov.in",
        "contact": "Toll-Free 15100",
        "summary": "Free legal representation, Lok Adalat mediation, and legal aid clinics across India.",
    },
    {
        "id": "labour-in",
        "name": "Chief Labour Commissioner / Samadhan Portal",
        "jurisdictions": ["India"],
        "domains": ["employment"],
        "service_type": "government_agency",
        "url": "https://samadhan.labour.gov.in",
        "contact": "Central Labour Portal",
        "summary": "Industrial dispute conciliation and unpaid wage / overtime claims.",
    },
    {
        "id": "nch-in",
        "name": "National Consumer Helpline (NCH)",
        "jurisdictions": ["India"],
        "domains": ["consumer"],
        "service_type": "ombudsman",
        "url": "https://consumerhelpline.gov.in",
        "contact": "Helpline 1915",
        "summary": "Pre-litigation consumer grievance resolution and refund escalation.",
    },
    {
        "id": "lsc-us",
        "name": "Legal Services Corporation / LawHelp.org",
        "jurisdictions": ["US", "United States"],
        "domains": ["housing", "family", "employment", "consumer", "civil_rights"],
        "service_type": "pro_bono_clinic",
        "url": "https://www.lawhelp.org",
        "contact": "State Legal Aid Directory",
        "summary": "Connects eligible US residents with state civil legal aid offices and clinics.",
    },
    {
        "id": "dol-whd-us",
        "name": "U.S. Department of Labor — Wage & Hour Division",
        "jurisdictions": ["US", "United States"],
        "domains": ["employment"],
        "service_type": "government_agency",
        "url": "https://www.dol.gov/agencies/whd",
        "contact": "1-866-487-9243",
        "summary": "Enforces FLSA minimum wage, overtime pay, and workplace leave rights.",
    },
    {
        "id": "citizens-advice-uk",
        "name": "Citizens Advice UK",
        "jurisdictions": ["UK", "United Kingdom"],
        "domains": ["housing", "employment", "consumer", "family", "immigration"],
        "service_type": "free_legal_aid",
        "url": "https://www.citizensadvice.org.uk",
        "contact": "Adviceline 0800 144 8848",
        "summary": "Free confidential guidance on tenancy, employment, consumer, and debt matters.",
    },
    {
        "id": "acas-uk",
        "name": "ACAS (Advisory, Conciliation and Arbitration Service)",
        "jurisdictions": ["UK", "United Kingdom"],
        "domains": ["employment"],
        "service_type": "ombudsman",
        "url": "https://www.acas.org.uk",
        "contact": "0300 123 1100",
        "summary": "Free workplace dispute early conciliation before employment tribunal filings.",
    },
    {
        "id": "unhcr-global",
        "name": "UNHCR Help & Legal Protection",
        "jurisdictions": ["General", "EU", "US", "UK", "India"],
        "domains": ["immigration", "civil_rights"],
        "service_type": "pro_bono_clinic",
        "url": "https://help.unhcr.org",
        "contact": "Country Asylum Desks",
        "summary": "Asylum guidance, refugee legal protection, and non-refoulement assistance.",
    },
    {
        "id": "business-mediation-global",
        "name": "UNCITRAL / Commercial Small-Claims Mediation Desk",
        "jurisdictions": ["General", "India", "US", "UK", "EU"],
        "domains": ["business", "consumer", "other"],
        "service_type": "mediation",
        "url": "https://uncitral.un.org",
        "contact": "Local Chamber Mediation",
        "summary": "Low-cost commercial arbitration and invoice dispute mediation referrals.",
    },
]


def match_resources(
    domain: str = "",
    jurisdiction: str = "",
    query: str = "",
    limit: int = 10,
) -> list[dict]:
    """Filter and score legal aid directory entries by domain, jurisdiction, and keyword."""
    dom = (domain or "").strip().lower()
    jur = (jurisdiction or "").strip().lower()
    kw = (query or "").strip().lower()

    results: list[tuple[int, dict]] = []
    for entry in LEGAL_AID_DIRECTORY:
        score = 0
        if dom:
            if dom in [d.lower() for d in entry["domains"]]:
                score += 5
            else:
                continue
        if jur:
            jurs_l = [j.lower() for j in entry["jurisdictions"]]
            if any(jur in j or j in jur for j in jurs_l):
                score += 4
            elif "general" in jurs_l:
                score += 1
            else:
                continue
        if kw:
            hay = f"{entry['name']} {entry['summary']} {entry['service_type']}".lower()
            if kw in hay:
                score += 3
            else:
                continue
        if not dom and not jur and not kw:
            score = 1
        item = dict(entry)
        item["match_score"] = score
        results.append((score, item))

    results.sort(key=lambda pair: (-pair[0], pair[1]["name"]))
    return [item for _, item in results[:limit]]
