from app import nlu


def test_numbers_to_hindi():
    assert nlu.num_to_hindi(3600) == "तीन हज़ार छह सौ"
    assert nlu.num_to_hindi(3163) == "तीन हज़ार एक सौ तिरसठ"
    assert nlu.rupees_hi(30.6) == "तीस रुपये साठ पैसे"


def test_digits_mixed():
    assert nlu.extract_digits("एक चार शून्य शून्य 3") == "14003"
    assert nlu.extract_digits("one four ० ० तीन") == "14003"
    assert nlu.extract_digits("MP-14-003") == "14003"


def test_yes_no_dialects():
    for y in ["हाँ", "हओ", "जी हाँ", "हाँ सही है", "haan", "हाँ कर दो"]:
        assert nlu.yes_no(y) is True, y
    for n in ["नहीं", "ना", "गलत है", "nahi", "नईं"]:
        assert nlu.yes_no(n) is False, n
    assert nlu.yes_no("पता नहीं क्या") is False
    assert nlu.yes_no("आम") is None


def test_intents():
    assert nlu.intent("मैंने बीस दिन पहले काम किया, अभी तक पैसा नहीं मिला") == "wages_unpaid"
    assert nlu.intent("काम करो तो पइसा नई मिलो") == "wages_unpaid"          # Bundeli
    assert nlu.intent("payment nahi aaya abhi tak") == "wages_unpaid"        # Hinglish
    assert nlu.intent("काम माँगा पर काम नहीं मिला") == "work_not_given"
    assert nlu.days_ago("बीस दिन हो गए") == 20
    assert nlu.days_ago("20 din") == 20


def test_name_matching_variants():
    assert nlu.name_similarity("मेरा नाम सुकदेव है", "सुखदेव") > 0.8
    assert nlu.name_similarity("Sukhdev", "सुखदेव") > 0.8
    assert nlu.name_similarity("कमला", "सुखदेव") < 0.5


def test_llm_json_parsing_handles_think_tags_and_prose():
    from app import llm
    out = llm._parse_json('<think>hmm</think> Sure: {"intent": "wages_unpaid", "days_ago": 20, "english_gloss": "No pay"} ok')
    assert out["intent"] == "wages_unpaid" and out["days_ago"] == 20 and out["digits"] is None
    assert llm.extract("कुछ", "x") is None  # no keys -> rules only


def test_llm_output_normalised():
    from app import llm
    out = llm._parse_json('```json\n{"intent": "provide job card", "yes_no": "yes", "digits": "14-006", "days_ago": "20"}\n```')
    assert out["intent"] is None and out["yes_no"] is True and out["digits"] == "14006" and out["days_ago"] == 20
