from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)


def call(phone, turns):
    r = c.post("/api/call/start", json={"phone": phone}).json()
    sid, outs = r["session"], [r]
    for t in turns:
        data = {"dtmf": t[1:]} if t.startswith("#") else {"text": t}
        outs.append(c.post(f"/api/call/{sid}/turn", data=data).json())
    return outs


def test_sukhdev_by_name_files_grievance_and_followup():
    c.post("/api/demo/reset")
    o = call("9876500001", ["बीस दिन पहले काम किया, पैसा नहीं मिला", "कार्ड नहीं है", "सुकदेव", "रामप्रसाद", "गंज", "हओ", "हाँ"])
    ent = o[6]["card"]
    assert ent["type"] == "entitlement" and ent["stage_level"] == "state" and ent["wages_owed"] == 3600
    g = o[7]["grievance"]
    assert g["ref"].startswith("HAQ-") and o[7]["sms"] and o[7]["end"]
    assert "Rules breached" in g["draft"] and "0.05%" in g["draft"]
    # officer updates status; worker calls again and hears it
    c.post(f"/api/grievances/{g['ref']}/status", json={"status": "fto_signed"})
    again = call("9876500001", ["नहीं"])
    assert again[0]["card"]["type"] == "status"
    assert "हस्ताक्षर" in " ".join(l["hi"] for l in again[0]["say"])
    assert again[1]["end"]
    m = c.get("/api/map").json()
    assert sum(b["from_calls"] for b in m["blocks"]) == 1


def test_jobcard_digits_and_keypad():
    o = call("9000000000", ["#1", "एक चार शून्य शून्य छह शून्य एक एक शून्य शून्य दो तीन एक", "#1", "#1"])
    assert o[2]["expect"] == "yesno"
    assert o[3]["card"]["stage_level"] == "centre"   # Kamla — money stuck at the Centre
    assert o[4]["grievance"]["channel"].startswith("CPGRAMS")


def test_misheard_twice_goes_to_volunteer():
    o = call("9000000001", ["ब्लाह", "कुछ और"])
    assert o[1]["flags"][0].startswith("retry") and not o[1]["end"]
    assert o[2]["end"] and any(f.startswith("escalated") for f in o[2]["flags"])
    assert c.get("/api/escalations").json()[0]["phone"] == "9000000001"


def test_low_confidence_triggers_reprompt():
    r = c.post("/api/call/start", json={"phone": "9000000002"}).json()
    o = c.post(f"/api/call/{r['session']}/turn", data={"text": "पैसा नहीं मिला", "confidence": "0.2"}).json()
    assert o["state"] == "PROBLEM" and o["expect"] == "menu"


def test_unknown_identity_escalates_not_guesses():
    o = call("9000000003", ["पैसा नहीं मिला", "नहीं है", "झुन्नूलाल", "बिहारीलाल", "मुंबई", "दिल्ली"])
    assert o[-1]["end"] and any("identity_lookup_failed" in f for f in o[-1]["flags"])


def test_boots_without_keys():
    cfg = c.get("/api/config").json()
    assert cfg["stt"] == "browser" and cfg["nlu"] == "rules"
    assert c.get("/").status_code == 200 and c.get("/ops").status_code == 200
    assert c.get("/api/tts", params={"text": "राम राम"}).status_code == 204


def test_stt_outage_is_not_counted_as_misheard(monkeypatch):
    from app import config, speech

    async def down(wav, language="unknown"):
        return None
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(speech, "transcribe", down)
    r = c.post("/api/call/start", json={"phone": "9000000011"}).json()
    sid = r["session"]
    for _ in range(3):  # three outages in a row must never escalate the caller
        o = c.post(f"/api/call/{sid}/turn", files={"audio": ("t.wav", b"RIFF0000", "audio/wav")}).json()
        assert o["stt_failed"] and o["state"] == "PROBLEM"
    # client switches to browser speech; the call carries on normally
    o = c.post(f"/api/call/{sid}/turn", data={"text": "पैसा नहीं मिला", "stt_mode": "browser"}).json()
    assert o["state"] == "JOBCARD"


def test_two_judges_do_not_see_each_others_calls():
    call("9111111111", ["पैसा नहीं मिला", "नहीं है", "सुखदेव", "रामप्रसाद", "गंज", "हाँ", "हाँ"])
    fresh = c.post("/api/call/start", json={"phone": "9222222222"}).json()
    assert fresh["card"] is None and "फिर से स्वागत" not in fresh["say"][0]["hi"]


def test_sarvam_budget_cap(monkeypatch):
    from app import config, speech
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(config, "SARVAM_DAILY_LIMIT", 2)
    speech._budget.update(day=None, used=0)
    assert speech.sarvam_available(spend=True) and speech.sarvam_available(spend=True)
    assert not speech.sarvam_available(spend=True)


def test_demo_cases_from_the_test_case_panel():
    by_name = ["कार्ड नहीं है"]
    rajjo = call("9333000001", ["मज़दूरी का पैसा खाते में नहीं आया", *by_name, "रज्जो", "हीरालाल", "सरानी", "हाँ", "हाँ, शिकायत दर्ज कर दो"])
    assert rajjo[-2]["card"]["stage_level"] == "bank" and rajjo[-1]["sms"] and rajjo[-1]["end"]
    gopal = call("9333000002", ["पैसा नहीं मिला अभी", *by_name, "गोपाल", "मुन्नालाल", "हटवा", "हाँ"])
    assert gopal[-1]["end"] and gopal[-1]["card"]["days_late"] == 0 and not gopal[-1]["sms"]
    bhagwati = call("9333000003", ["पैसा नहीं मिला", *by_name, "भगवती", "किशनलाल", "पिपरिया", "हाँ"])
    assert bhagwati[-1]["end"] and "paid" in bhagwati[-1]["say"][0]["en"]
    nowork = call("9333000004", ["काम माँगा था पर काम नहीं मिला"])
    assert any("work_demand" in f for f in nowork[-1]["flags"])
