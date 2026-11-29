"""Drafts a correctly formatted grievance, routes it to the authority responsible for the
stage where the money is stuck, files it, and returns reference numbers.

Filing goes through `Channel`. The prototype ships `MockChannel`, which records the
complaint locally and issues a channel reference. Production adapters (VB-G RAM G grievance
platform, MP CM Helpline 181 portal, CPGRAMS) implement the same `file()` method.
"""
import random
from datetime import datetime

from . import config, db, rules
from .nlu import digits_spoken

STATUS = {
    "registered": ("Registered", "शिकायत दर्ज हो गई है, अधिकारी को भेज दी गई है"),
    "under_enquiry": ("Under enquiry", "अधिकारी जाँच कर रहे हैं"),
    "escalated": ("Escalated to next level", "समय पर जवाब न आने से शिकायत ऊपर के अधिकारी को भेज दी गई है"),
    "fto_signed": ("Payment order signed", "आपके भुगतान आदेश पर हस्ताक्षर हो गए हैं, पैसा जल्द खाते में आएगा"),
    "paid": ("Wages + compensation paid", "आपकी मज़दूरी और मुआवज़ा खाते में भेज दिया गया है"),
}


class MockChannel:
    name = "mock"

    def file(self, code: str) -> str:
        return f"{code}-{datetime.now():%y%m}-{random.randint(10000, 99999)}"


CHANNEL = MockChannel()


def draft(worker: dict, ent: rules.Entitlement, caller_words: str, ref: str) -> tuple[str, str, str]:
    st = rules.STAGES[ent.stage]
    authority = st["authority"].format(block=worker["block_en"], district=config.PILOT_DISTRICT,
                                       panchayat=worker["panchayat_en"])
    now = config.today().strftime("%d %B %Y")
    text = f"""GRIEVANCE UNDER THE {rules.ACT_NAME.upper()}
Filed by telephone through HAQ voice helpline on behalf of the worker   |   Ref: {ref}
Date: {now}

To: {authority}
Channel: {st['channel']}

Subject: Non-payment of wages for {ent.days_worked} days of work and claim for delay compensation ({ent.days_late} days late)

1. Worker
   Name: {worker['name_en']} ({worker['name_hi']}), S/o {worker['father_en']}
   Job card (Gramin Rozgar Guarantee Card): {worker['jobcard']}
   Village / Gram Panchayat: {worker['village_en']} / {worker['panchayat_en']}
   Block / District: {worker['block_en']} / {config.PILOT_DISTRICT}, {config.PILOT_STATE}

2. Facts (from the public scheme dashboard)
   Work: {ent.work_name}
   Muster roll closed on: {ent.muster_end}
   Days worked: {ent.days_worked}  x  wage rate Rs {ent.wage_rate}/day  =  Rs {ent.wages_owed:,}
   Payment was due by: {ent.due_date}
   Current payment status: {ent.stage_en}
   Days of delay as of today: {ent.days_late}

3. Rules breached
   (a) {rules.RULE_WAGE_DEADLINE}
   (b) {rules.RULE_DELAY_COMP}
   (c) {rules.RULE_GRIEVANCE}

4. Relief sought
   (a) Immediate payment of unpaid wages: Rs {ent.wages_owed:,.2f}
   (b) Delay compensation: Rs {ent.wages_owed:,} x 0.05% x {ent.days_late} days = Rs {ent.compensation:,.2f}
       (to be recalculated up to the actual date of payment; this claim must not be marked
       "compensation not due" without written reasons)
   (c) Written acknowledgement with registration number, and an enquiry report within 7 working days.

5. Worker's own words (transcribed from the call)
   "{caller_words}"

Identity and amounts were read back to the worker digit by digit and confirmed by voice before filing.
"""
    return text, authority, st["channel"]


def file_grievance(worker: dict, ent: rules.Entitlement, phone: str, caller_words: str) -> dict:
    while True:  # 6 digits, no leading zero: short enough to say back and write down
        short = str(random.randint(100000, 999999))
        if not db.q("SELECT 1 FROM grievances WHERE ref=?", (f"HAQ-{short}",)):
            break
    ref = f"HAQ-{short}"
    text, authority, channel = draft(worker, ent, caller_words, ref)
    channel_ref = CHANNEL.file(rules.STAGES[ent.stage]["channel_code"])
    ts = datetime.now().isoformat(timespec="seconds")
    st_en, st_hi = STATUS["registered"]
    db.x("INSERT INTO grievances (ref, channel_ref, worker_id, phone, block_en, stage, stage_level, authority,"
         " channel, wages_owed, compensation, days_late, draft, status, status_hi, created_at, updated_at)"
         " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
         (ref, channel_ref, worker["id"], phone, worker["block_en"], ent.stage, ent.stage_level, authority,
          channel, ent.wages_owed, ent.compensation, ent.days_late, text, "registered", st_hi, ts, ts))
    return {"ref": ref, "short": short, "channel_ref": channel_ref, "authority": authority,
            "channel": channel, "draft": text, "spoken": digits_spoken(short)}


def sms_text(g: dict, ent: rules.Entitlement) -> str:
    return (f"HAQ: आपकी शिकायत दर्ज हुई। नंबर {g['ref']}. बकाया मज़दूरी ₹{ent.wages_owed:,} + देरी मुआवज़ा "
            f"₹{ent.compensation:,.0f}. पैसा अटका: {ent.stage_level.upper()} स्तर. शिकायत भेजी: {g['channel']} "
            f"(संदर्भ {g['channel_ref']}). 7 दिन बाद इसी नंबर पर मिस्ड कॉल दें।")


def set_status(ref: str, status: str):
    en, hi = STATUS[status]
    db.x("UPDATE grievances SET status=?, status_hi=?, updated_at=? WHERE ref=?",
         (status, hi, datetime.now().isoformat(timespec="seconds"), ref))
