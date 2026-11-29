"""The call: a deterministic, transport-agnostic state machine.

Input per turn: what the caller said (text from any STT), optional keypad digits (DTMF),
optional recogniser confidence and detected language. Output: lines to speak (Hindi, with an
English gloss for the on-screen transcript), what kind of answer is expected next, and side
effects (lookup card, grievance, SMS). The same engine can sit behind a browser simulator, an
Exotel/Plivo voicebot stream, or an IVR.
"""
import uuid
from datetime import date, datetime
from pathlib import Path

from . import config, db, grievance, llm, nlu, rules

MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर",
             "नवंबर", "दिसंबर"]
STEPS = ["Describe", "Identify", "Confirm", "Lookup", "File", "SMS"]
AUTHORITY_HI = {
    "muster_pending": "ग्राम पंचायत के शिकायत अधिकारी",
    "fto_first_sign": "जनपद पंचायत के कार्यक्रम अधिकारी",
    "fto_second_sign": "ज़िला कार्यक्रम समन्वयक, यानी कलेक्टर",
    "centre_pending": "केंद्र सरकार के ग्रामीण विकास मंत्रालय",
    "bank_rejected": "जनपद पंचायत के कार्यक्रम अधिकारी",
}
KEYPAD_MENU = ("अगर बोलने में दिक्कत है तो बटन दबाइए। मज़दूरी नहीं मिली तो एक, काम नहीं मिला तो दो, "
               "पुरानी शिकायत की जानकारी के लिए तीन।")
KEYPAD_MENU_EN = "If speaking is hard, press: 1 wages not paid, 2 work not given, 3 status of old complaint."

SESSIONS: dict[str, "Call"] = {}


def date_hi(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{nlu.num_to_hindi(d.day)} {MONTHS_HI[d.month - 1]}"


def date_en(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%-d %b")


class Call:
    def __init__(self, phone: str):
        self.id = uuid.uuid4().hex[:12]
        self.phone = phone
        self.state = "START"
        self.step = 0
        self.misses: dict[str, int] = {}
        self.data: dict = {}
        self.worker: dict | None = None
        self.ent: rules.Entitlement | None = None
        self.problem_text = ""
        self.transcript: list[dict] = []
        self.audio: list[bytes] = []
        self.lookup_attempts = 0
        self.ended = False
        self.out: dict = {}

    # ---------- output helpers ----------
    def _reset_out(self):
        self.out = {"say": [], "expect": "speech", "card": None, "sms": None, "end": False, "flags": [],
                    "grievance": None}

    def say(self, hi: str, en: str, slow: bool = False):
        self.out["say"].append({"hi": hi, "en": en, "slow": slow})
        self.transcript.append({"who": "haq", "hi": hi, "en": en})

    def expect(self, kind: str):
        self.out["expect"] = kind

    def result(self) -> dict:
        return {**self.out, "state": self.state, "step": self.step, "steps": STEPS, "session": self.id}

    # ---------- entry points ----------
    def start(self) -> dict:
        self._reset_out()
        prev = db.q("SELECT g.*, w.name_hi FROM grievances g JOIN workers w ON w.id=g.worker_id "
                    "WHERE g.phone=? ORDER BY g.id DESC LIMIT 1", (self.phone,))
        if prev:
            g = prev[0]
            short = g["ref"].split("-")[1]
            self.data["returning"] = True
            self.say(f"राम राम {g['name_hi']} जी! हक़ में आपका फिर से स्वागत है। यह कॉल मुफ़्त है।",
                     f"Ram Ram {g['name_hi']}! Welcome back to HAQ. This call is free.")
            self.say(f"आपकी शिकायत नंबर {nlu.digits_spoken(short)} की ताज़ा जानकारी: {g['status_hi']}।",
                     f"Latest on complaint {g['ref']}: {grievance.STATUS[g['status']][0]}.", slow=True)
            self.out["card"] = {"type": "status", "ref": g["ref"], "status": grievance.STATUS[g["status"]][0],
                                "updated": g["updated_at"], "authority": g["authority"]}
            self.say("क्या कोई और परेशानी है? अपनी बोली में बताइए, नहीं तो फ़ोन रख दीजिए।",
                     "Any other problem? Tell me in your own words, or hang up.")
        else:
            self.say("राम राम! मैं हक़ हूँ, रोज़गार गारंटी में आपकी मज़दूरी और हक़ की जानकारी देने वाली मुफ़्त सेवा।",
                     "Ram Ram! I am HAQ, a free service that tells you about your wages and rights under the job guarantee.")
            self.say("अपनी परेशानी अपनी बोली में बताइए। जैसे, मैंने काम किया, पैसा नहीं मिला।",
                     "Tell me your problem in your own words. For example: I worked, but did not get paid.")
        self.state = "PROBLEM"
        return self.result()

    def turn(self, text: str = "", dtmf: str = "", confidence: float | None = None,
             language: str | None = None, audio: bytes | None = None) -> dict:
        self._reset_out()
        if self.ended:
            self.out["end"] = True
            return self.result()
        text = (text or "").strip()
        dtmf = (dtmf or "").strip().rstrip("#")
        if audio:
            self.audio.append(audio)
        if text or dtmf:
            self.transcript.append({"who": "caller", "hi": text or f"[keypad {dtmf}]", "en": "",
                                    "confidence": confidence, "language": language})

        if language and not language.startswith(("hi", "en", "unknown")) and not dtmf:
            self.say("माफ़ कीजिए, अभी हक़ हिंदी और बुंदेली में बात करता है। आपकी भाषा बोलने वाले स्वयंसेवक आपको वापस कॉल करेंगे।",
                     f"Sorry, HAQ currently speaks Hindi/Bundeli. A volunteer who speaks {language} will call you back.")
            return self._escalate(f"unsupported_language:{language}")

        if not text and not dtmf:
            return self._miss("silence")
        if confidence is not None and 0 < confidence < 0.45 and not dtmf:
            return self._miss("low_confidence")

        handler = getattr(self, f"_on_{self.state.lower()}")
        handler(text, dtmf)
        return self.result()

    # ---------- failure handling ----------
    def _miss(self, why: str) -> dict:
        n = self.misses[self.state] = self.misses.get(self.state, 0) + 1
        if n >= 2:
            self.say("माफ़ कीजिए, मैं आपकी बात ठीक से समझ नहीं पाया। मैंने आपकी आवाज़ रिकॉर्ड कर ली है।",
                     "Sorry, I couldn't understand clearly. I have kept your recording.")
            self.say("एक स्वयंसेवक आज ही इसी नंबर पर आपको वापस कॉल करेंगे। अंदाज़ा नहीं लगाऊँगा, आपके पैसे का मामला है।",
                     "A volunteer will call you back on this number today. I won't guess, because this is your money.")
            return self._escalate(f"misheard_twice:{self.state}:{why}")
        reprompt = {
            "PROBLEM": ("माफ़ कीजिए, ठीक से सुनाई नहीं दिया। अपनी परेशानी फिर से बताइए। " + KEYPAD_MENU,
                        "Sorry, I didn't catch that. Please say it again. " + KEYPAD_MENU_EN),
            "JOBCARD": ("माफ़ कीजिए, नंबर साफ़ नहीं आया। जॉब कार्ड का नंबर एक-एक अंक धीरे बोलिए, या बटन से डालकर हैश दबाइए। कार्ड नहीं है तो बोलिए 'नहीं है'।",
                        "Sorry, the number wasn't clear. Say the job card number slowly digit by digit, or type it and press #. If you don't have it, say 'I don't have it'."),
        }.get(self.state, ("माफ़ कीजिए, फिर से बोलिए। हाँ के लिए एक, नहीं के लिए दो दबा सकते हैं।",
                          "Sorry, please say that again. You can press 1 for yes, 2 for no."))
        self.say(*reprompt)
        self.out["flags"].append(f"retry:{why}")
        if self.state in ("PROBLEM",):
            self.expect("menu")
        return self.result()

    def _escalate(self, reason: str) -> dict:
        rec = None
        if self.audio:
            p = config.DATA_DIR / "recordings" / f"{self.id}.wav"
            p.write_bytes(self.audio[-1])
            rec = p.name
        db.add_escalation(self.phone, reason, self.state, self.transcript, rec,
                          datetime.now().isoformat(timespec="seconds"))
        self.out["flags"].append(f"escalated:{reason}")
        self.out["card"] = {"type": "escalation", "reason": reason, "recording": rec}
        return self._end()

    def _end(self) -> dict:
        self.ended = True
        self.state = "END"
        self.out["end"] = True
        self.expect("none")
        return self.result()

    # ---------- states ----------
    def _on_problem(self, text: str, dtmf: str):
        it = nlu.DTMF_INTENT.get(dtmf) if dtmf else nlu.intent(text)
        if self.data.get("returning") and it is None and nlu.yes_no(text) is False:
            self.say("ठीक है। धन्यवाद, राम राम।", "Okay. Thank you, Ram Ram.")
            self._end()
            return
        ago = nlu.days_ago(text)
        if it is None:
            ex = llm.extract(text, "a description of their problem with the job guarantee scheme")
            if ex:
                it = ex["intent"] if ex["intent"] in ("wages_unpaid", "work_not_given", "status_check") else None
                ago = ago or ex.get("days_ago")
                if self.transcript and ex.get("english_gloss"):
                    self.transcript[-1]["en"] = ex["english_gloss"]
        if it is None:
            self._miss("intent_unclear")
            return
        self.problem_text = text or f"[keypad {dtmf}]"
        self.data["intent"] = it
        if it == "work_not_given":
            self.say("समझ गया। आपने काम माँगा पर काम नहीं मिला। क़ानून के अनुसार काम माँगने के पंद्रह दिन में काम या बेरोज़गारी भत्ता मिलना चाहिए।",
                     "Understood. You asked for work and didn't get it. By law you must get work within 15 days of asking, or an unemployment allowance.")
            self.say("यह शिकायत अभी हमारा स्वयंसेवक दर्ज करेगा। वे आज ही आपको वापस कॉल करेंगे।",
                     "A volunteer will register this complaint and call you back today.")
            self._escalate("work_demand")
            return
        if it == "status_check":
            self.say("आपकी पिछली शिकायत इस नंबर पर नहीं मिली। चलिए आपका भुगतान देखते हैं।",
                     "No earlier complaint found for this number. Let's check your payment.")
        else:
            gist = f", {nlu.num_to_hindi(ago)} दिन से" if ago else ""
            self.say(f"समझ गया। आपने काम किया, पर मज़दूरी नहीं मिली{gist}। मैं आपका भुगतान देखता हूँ।",
                     f"Understood. You worked but haven't been paid{f' for {ago} days' if ago else ''}. Let me check your payment.")
        self.say("अपने जॉब कार्ड का नंबर बोलिए, एक-एक अंक। कार्ड पास में नहीं है तो बोलिए, 'नहीं है'।",
                 "Say your job card number, digit by digit. If you don't have the card, say 'I don't have it'.")
        self.state, self.step = "JOBCARD", 1
        self.expect("digits")

    def _on_jobcard(self, text: str, dtmf: str):
        if not dtmf and nlu.says_no_card(text):
            self._ask_name()
            return
        digits = dtmf or nlu.extract_digits(text)
        if len(digits) < 6 and text:
            ex = llm.extract(text, "their job card number (digits)")
            if ex and ex.get("digits"):
                digits = "".join(c for c in ex["digits"] if c.isdigit())
        if len(digits) < 6:
            self._miss("jobcard_digits")
            return
        self.data["jc_digits"] = digits
        self.say(f"आपने बोला: {nlu.digits_spoken(digits)}।", f"You said: {' '.join(digits)}.", slow=True)
        self.say("सही है तो 'हाँ' बोलिए या एक दबाइए। ग़लत है तो 'नहीं' या दो।",
                 "If correct, say 'yes' or press 1. If wrong, say 'no' or press 2.")
        self.state, self.step = "CONFIRM_JC", 2
        self.expect("yesno")

    def _yn(self, text: str, dtmf: str) -> bool | None:
        if dtmf in ("1", "2"):
            return dtmf == "1"
        yn = nlu.yes_no(text)
        if yn is None and text:
            ex = llm.extract(text, "a yes or no confirmation")
            yn = ex.get("yes_no") if ex else None
        return yn

    def _on_confirm_jc(self, text: str, dtmf: str):
        yn = self._yn(text, dtmf)
        if yn is None:
            self._miss("yesno")
            return
        if not yn:
            self.misses["JOBCARD"] = self.misses.get("JOBCARD", 0) + 1
            if self.misses["JOBCARD"] >= 2:
                self.say("कोई बात नहीं, नाम से ढूँढते हैं।", "No problem, let's find you by name.")
                self._ask_name()
                return
            self.say("ठीक है, नंबर फिर से बोलिए, धीरे-धीरे।", "Okay, say the number again, slowly.")
            self.state, self.step = "JOBCARD", 1
            self.expect("digits")
            return
        d = self.data["jc_digits"]
        rows = db.q("SELECT * FROM workers WHERE jobcard_digits = ? OR jobcard_digits LIKE ?", (d, f"%{d}"))
        if len(rows) == 1:
            self.worker = rows[0]
            self._lookup_and_explain()
            return
        self.say("इस नंबर से कोई जॉब कार्ड नहीं मिला। कोई बात नहीं, नाम से ढूँढते हैं।",
                 "No job card found with that number. No problem, let's search by name.")
        self._ask_name()

    def _ask_name(self):
        self.say("अपना पूरा नाम बोलिए।", "Please say your full name.")
        self.state, self.step = "NAME", 1

    def _take_name(self, text: str, what: str) -> str | None:
        name = nlu.clean_name(text)
        if not name:
            ex = llm.extract(text, what)
            name = (ex or {}).get("person_name") or ""
        return name or None

    def _on_name(self, text, dtmf):
        n = self._take_name(text, "their own name")
        if not n:
            self._miss("name")
            return
        self.data["name"] = n
        self.say("पिता का नाम बोलिए।", "Father's name, please.")
        self.state = "FATHER"

    def _on_father(self, text, dtmf):
        n = self._take_name(text, "their father's name")
        if not n:
            self._miss("father")
            return
        self.data["father"] = n
        self.say("आपके गाँव का नाम?", "Name of your village?")
        self.state = "VILLAGE"

    def _on_village(self, text, dtmf):
        v = self._take_name(text, "their village name")
        if not v:
            self._miss("village")
            return
        self.data["village"] = v
        self._match_identity()

    def _on_panchayat(self, text, dtmf):
        p = self._take_name(text, "their gram panchayat or block name")
        if not p:
            self._miss("panchayat")
            return
        self.data["panchayat"] = p
        self._match_identity()

    def _match_identity(self):
        self.lookup_attempts += 1
        d = self.data
        scored = []
        for w in db.q("SELECT * FROM workers"):
            s = (0.5 * nlu.name_similarity(d["name"], w["name_hi"]) +
                 0.3 * nlu.name_similarity(d["father"], w["father_hi"]) +
                 0.2 * nlu.name_similarity(d["village"], w["village_hi"]))
            if d.get("panchayat"):
                s = 0.8 * s + 0.2 * max(nlu.name_similarity(d["panchayat"], w["panchayat_hi"]),
                                        nlu.name_similarity(d["panchayat"], w["block_hi"]))
            scored.append((s, w))
        scored.sort(key=lambda t: -t[0])
        best, second = scored[0], scored[1] if len(scored) > 1 else (0, None)
        if best[0] >= 0.72 and best[0] - second[0] >= 0.06:
            w = self.worker = best[1]
            self.say(f"आप हैं {w['name_hi']}, पिता {w['father_hi']}, गाँव {w['village_hi']}, ब्लॉक {w['block_hi']}।",
                     f"You are {w['name_en']}, father {w['father_en']}, village {w['village_en']}, block {w['block_en']}.", slow=True)
            self.say("सही है तो 'हाँ' बोलिए या एक दबाइए। ग़लत है तो 'नहीं' या दो।",
                     "If correct, say 'yes' or press 1. If wrong, say 'no' or press 2.")
            self.out["card"] = {"type": "identity", "match": round(best[0], 2),
                                "worker": {k: w[k] for k in ("name_en", "father_en", "village_en", "block_en", "jobcard")}}
            self.state, self.step = "CONFIRM_ID", 2
            self.expect("yesno")
            return
        if self.lookup_attempts < 2:
            self.say("आपका रिकॉर्ड पक्का नहीं मिला। अपनी ग्राम पंचायत या ब्लॉक का नाम बोलिए।",
                     "I couldn't find your record for sure. Say your gram panchayat or block name.")
            self.state = "PANCHAYAT"
            return
        self.say("माफ़ कीजिए, आपका रिकॉर्ड पक्का नहीं मिल पाया। ग़लत आदमी के नाम पर शिकायत नहीं करूँगा।",
                 "Sorry, I couldn't find your record with certainty. I won't file under the wrong person.")
        self.say("एक स्वयंसेवक आज आपको इसी नंबर पर वापस कॉल करके मदद करेंगे।",
                 "A volunteer will call you back on this number today to help.")
        self._escalate("identity_lookup_failed")

    def _on_confirm_id(self, text, dtmf):
        yn = self._yn(text, dtmf)
        if yn is None:
            self._miss("yesno")
            return
        if yn:
            self._lookup_and_explain()
            return
        self.worker = None
        if self.lookup_attempts >= 2:
            self.say("माफ़ कीजिए। एक स्वयंसेवक आज आपको वापस कॉल करेंगे।", "Sorry. A volunteer will call you back today.")
            self._escalate("identity_rejected_by_caller")
            return
        self.say("ठीक है। अपनी ग्राम पंचायत या ब्लॉक का नाम बोलिए, मैं फिर से ढूँढता हूँ।",
                 "Okay. Say your gram panchayat or block name and I'll search again.")
        self.state, self.step = "PANCHAYAT", 1

    def _lookup_and_explain(self):
        w = self.worker
        self.step = 3
        musters = db.q("SELECT * FROM musters WHERE worker_id=? ORDER BY end_date", (w["id"],))
        unpaid = [m for m in musters if m["stage"] != "paid"]
        if not unpaid:
            last = musters[-1] if musters else None
            self.out["card"] = {"type": "paid", "worker": w["name_en"], "jobcard": w["jobcard"],
                                "block": w["block_en"], "last_work": last["work_name_en"] if last else None,
                                "last_end": last["end_date"] if last else None,
                                "days": last["days_worked"] if last else 0,
                                "amount": (last["days_worked"] * (last["wage_rate"] or config.WAGE_RATE)) if last else 0}
            self.say(f"{w['name_hi']} जी, आपकी सारी मज़दूरी का भुगतान हो चुका है।",
                     f"{w['name_en']}, all your wages have been paid.")
            if last:
                self.say(f"आख़िरी काम {last['work_name']} का पैसा खाते में भेजा गया था।",
                         f"Payment for the last work, {last['work_name_en']}, was sent to your account.")
            self.say("अगर फिर भी खाते में नहीं आया, तो बैंक से पासबुक चढ़वाइए, या दोबारा मिस्ड कॉल दें। राम राम।",
                     "If it still hasn't reached your account, update your passbook at the bank, or call again. Ram Ram.")
            self._end()
            return
        ents = [rules.compute_entitlement(m) for m in unpaid]
        e = self.ent = max(ents, key=lambda x: x.days_late)
        m = unpaid[ents.index(e)]
        self.data["muster"] = m
        self.out["card"] = {"type": "entitlement", "worker": w["name_en"], "jobcard": w["jobcard"],
                            "block": w["block_en"], "muster_no": m["muster_no"], "work_en": m["work_name_en"],
                            **e.dict(), "rate_pct": config.DELAY_COMP_RATE_PER_DAY * 100,
                            "deadline_days": config.PAYMENT_DEADLINE_DAYS}
        self.say(f"{w['name_hi']} जी, आपने {e.work_name} में {nlu.num_to_hindi(e.days_worked)} दिन काम किया। "
                 f"{date_hi(e.muster_end)} को हाज़िरी बंद हुई।",
                 f"{w['name_en']}, you worked {e.days_worked} days on {m['work_name_en']}. The muster roll closed on {date_en(e.muster_end)}.")
        self.say(f"आपकी मज़दूरी {nlu.rupees_hi(e.wages_owed)} बनती है।",
                 f"Your wages come to ₹{e.wages_owed:,}.", slow=True)
        if e.days_late == 0:
            self.say(f"क़ानून के अनुसार यह पैसा {date_hi(e.due_date)} तक आना चाहिए। अभी समय बाकी है। तब तक न आए तो दोबारा मिस्ड कॉल दें।",
                     f"By law this is due by {date_en(e.due_date)}. There is still time. If it hasn't come by then, call again.")
            self._end()
            return
        self.say(f"यह पैसा {date_hi(e.due_date)} तक मिल जाना चाहिए था। आज {nlu.num_to_hindi(e.days_late)} दिन की देरी हो चुकी है।",
                 f"It should have been paid by {date_en(e.due_date)}. It is now {e.days_late} days late.")
        self.say("क़ानून कहता है, देरी हुई तो हर दिन, बकाया का शून्य दशमलव शून्य पाँच प्रतिशत मुआवज़ा मिलेगा।",
                 "The law says: for every day of delay you get 0.05% of the unpaid wages as compensation.")
        self.say(f"आपका देरी मुआवज़ा {nlu.rupees_hi(e.compensation)} बनता है। यह आपका हक़ है।",
                 f"Your delay compensation is ₹{e.compensation:,.2f}. This is your right.", slow=True)
        self.say(f"कुल मिलाकर {nlu.rupees_hi(e.total)}। दोबारा: {nlu.rupees_hi(e.total)}।",
                 f"Total: ₹{e.total:,.2f}. Again: ₹{e.total:,.2f}.", slow=True)
        self.say(f"आपका पैसा अभी {e.stage_hi}।", f"Your money is stuck at: {e.stage_en}.")
        self.say(f"क्या मैं आपकी तरफ़ से {AUTHORITY_HI[e.stage]} को शिकायत दर्ज कर दूँ? 'हाँ' बोलिए या एक दबाइए।",
                 f"Shall I file a complaint for you with {rules.STAGES[e.stage]['authority'].format(block=w['block_en'], district=config.PILOT_DISTRICT, panchayat=w['panchayat_en'])}? Say 'yes' or press 1.")
        self.state = "OFFER"
        self.expect("yesno")

    def _map_event(self):
        e = self.ent
        bucket = "<2k" if e.wages_owed < 2000 else "2k-5k" if e.wages_owed <= 5000 else ">5k"
        db.x("INSERT INTO map_events (block_en, issue, stage_level, days_late, amount_bucket, week, source)"
             " VALUES (?,?,?,?,?,?, 'call')",
             (self.worker["block_en"], self.data.get("intent", "wages_unpaid"), e.stage_level, e.days_late,
              bucket, config.today().strftime("%G-W%V")))

    def _on_offer(self, text, dtmf):
        yn = self._yn(text, dtmf)
        if yn is None:
            self._miss("yesno")
            return
        self._map_event()
        if not yn:
            self.say("ठीक है, शिकायत दर्ज नहीं की। जब चाहें दोबारा मिस्ड कॉल दें, हिसाब यहीं मिलेगा। राम राम।",
                     "Okay, no complaint filed. Give a missed call anytime; your account will be here. Ram Ram.")
            self._end()
            return
        self.step = 4
        g = grievance.file_grievance(self.worker, self.ent, self.phone, self.problem_text)
        self.out["grievance"] = g
        self.say(f"आपकी शिकायत {AUTHORITY_HI[self.ent.stage]} को भेज दी गई है, नियम और हिसाब के साथ।",
                 f"Your complaint has been sent to {g['authority']}, with the rule and the calculation.")
        self.say(f"आपका शिकायत नंबर लिख लीजिए: {g['spoken']}।", f"Note your complaint number: {g['short']}.", slow=True)
        self.say(f"फिर से: {g['spoken']}।", f"Again: {g['short']}.", slow=True)
        sms = grievance.sms_text(g, self.ent)
        db.log_sms(self.phone, sms, datetime.now().isoformat(timespec="seconds"))
        self.out["sms"] = sms
        self.step = 5
        self.say("यह नंबर और अगला कदम आपको SMS से भी भेज दिया है, ताकि कोई भी पढ़कर मदद कर सकता है।",
                 "I've also sent this number and the next step by SMS, so anyone nearby can read it and help.")
        self.say("नियम के अनुसार सात कामकाजी दिन में जाँच होनी चाहिए। सात दिन बाद इसी नंबर पर मिस्ड कॉल दीजिए, मैं ताज़ा जानकारी बताऊँगा। राम राम।",
                 "By the rules, the enquiry must happen within 7 working days. Give a missed call after 7 days for an update. Ram Ram.")
        self._end()


def new_call(phone: str) -> Call:
    c = Call(phone)
    SESSIONS[c.id] = c
    if len(SESSIONS) > 500:
        for k in list(SESSIONS)[:100]:
            SESSIONS.pop(k, None)
    return c
