"""The law, as code. Deterministic: no model is ever asked to compute money."""
from dataclasses import dataclass, asdict
from datetime import date, timedelta

from . import config

# Citations used in spoken explanations and in drafted grievances.
ACT_NAME = "Viksit Bharat Guarantee for Rozgar and Ajeevika Mission (Gramin) Act (VB-G RAM G)"
ACT_SHORT = "VB-G RAM G Act"
RULE_WAGE_DEADLINE = (
    f"{ACT_SHORT} (in force 1 July 2026): wages are payable weekly and in any case within "
    f"{config.PAYMENT_DEADLINE_DAYS} days of the closure of the muster roll."
)
RULE_DELAY_COMP = (
    f"{ACT_SHORT}: a worker is entitled to delay compensation at "
    f"{config.DELAY_COMP_RATE_PER_DAY * 100:.2f}% of the unpaid wages per day of delay, from day "
    f"{config.PAYMENT_DEADLINE_DAYS + 1} after closure of the muster roll."
)
RULE_GRIEVANCE = (
    "VB-G RAM G Grievance Redressal Rules, 2026 (G.S.R. 966(E), 2 Nov 2026): complaints may be made by "
    "telephone/helpline; registration cannot be refused on grounds of format or language; enquiry within "
    "7 working days; unresolved complaints auto-escalate to the next level after 15 days."
)

# Where a payment can be stuck, who is responsible, and where to complain.
STAGES = {
    "muster_pending": {
        "level": "panchayat",
        "hi": "पंचायत स्तर पर, हाज़िरी (मस्टर रोल) अभी तक बंद या जाँची नहीं गई है",
        "en": "Panchayat level: muster roll not yet closed/verified",
        "authority": "Gram Panchayat Grievance Officer, {panchayat} (via Programme Officer, Janpad Panchayat {block})",
        "channel": "VB-G RAM G grievance platform + MP CM Helpline (181)",
        "channel_code": "GRV",
    },
    "fto_first_sign": {
        "level": "state",
        "hi": "राज्य स्तर पर, ब्लॉक ने भुगतान आदेश पर पहला हस्ताक्षर नहीं किया है",
        "en": "State level: Fund Transfer Order awaiting 1st signature at block",
        "authority": "Programme Officer, Janpad Panchayat {block}",
        "channel": "VB-G RAM G grievance platform + MP CM Helpline (181)",
        "channel_code": "GRV",
    },
    "fto_second_sign": {
        "level": "state",
        "hi": "राज्य स्तर पर, भुगतान आदेश पर दूसरा हस्ताक्षर बाकी है",
        "en": "State level: Fund Transfer Order awaiting 2nd signature",
        "authority": "District Programme Coordinator (Collector), {district}",
        "channel": "VB-G RAM G grievance platform + MP CM Helpline (181)",
        "channel_code": "GRV",
    },
    "centre_pending": {
        "level": "centre",
        "hi": "केंद्र स्तर पर, राज्य ने आदेश भेज दिया है, केंद्र से पैसा जारी होना बाकी है",
        "en": "Centre level: FTO signed and sent; awaiting fund release by the Centre",
        "authority": "Joint Secretary (Rural Employment), Ministry of Rural Development",
        "channel": "CPGRAMS (pgportal.gov.in)",
        "channel_code": "CPG",
    },
    "bank_rejected": {
        "level": "bank",
        "hi": "बैंक स्तर पर, खाते या आधार में गड़बड़ी के कारण पैसा लौट आया है",
        "en": "Bank level: payment rejected (account/Aadhaar mismatch)",
        "authority": "Programme Officer, Janpad Panchayat {block}",
        "channel": "VB-G RAM G grievance platform + MP CM Helpline (181)",
        "channel_code": "GRV",
    },
    "paid": {
        "level": "paid",
        "hi": "भुगतान हो चुका है",
        "en": "Paid",
        "authority": "",
        "channel": "",
        "channel_code": "",
    },
}


@dataclass
class Entitlement:
    work_name: str
    days_worked: int
    wage_rate: int
    wages_owed: int
    muster_end: str
    due_date: str
    days_late: int
    compensation: float
    total: float
    stage: str
    stage_level: str
    stage_hi: str
    stage_en: str

    def dict(self):
        return asdict(self)


def compute_entitlement(muster: dict, today: date | None = None) -> Entitlement:
    today = today or config.today()
    end = date.fromisoformat(muster["end_date"])
    due = end + timedelta(days=config.PAYMENT_DEADLINE_DAYS)
    rate = muster.get("wage_rate") or config.WAGE_RATE
    owed = muster["days_worked"] * rate
    paid = muster["stage"] == "paid"
    late = 0 if paid else max(0, (today - due).days)
    comp = round(owed * config.DELAY_COMP_RATE_PER_DAY * late, 2)
    st = STAGES[muster["stage"]]
    return Entitlement(
        work_name=muster["work_name"],
        days_worked=muster["days_worked"],
        wage_rate=rate,
        wages_owed=owed,
        muster_end=end.isoformat(),
        due_date=due.isoformat(),
        days_late=late,
        compensation=comp,
        total=round(owed + comp, 2),
        stage=muster["stage"],
        stage_level=st["level"],
        stage_hi=st["hi"],
        stage_en=st["en"],
    )
