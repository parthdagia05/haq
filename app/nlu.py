"""Rule-based understanding for Hindi, Bundeli and Hindi-English code-mixed speech.

Works offline with no keys. An optional LLM pass (llm.py) is only consulted when
these rules cannot resolve an utterance.
"""
import re
import unicodedata
from difflib import SequenceMatcher

HINDI_NUMS = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
    "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
    "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
    "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
    "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
    "सत्तासी अट्ठासी नवासी नब्बे इक्यानबे बानबे तिरानबे चौरानबे पचानबे छियानबे सत्तानबे अट्ठानबे "
    "निन्यानबे"
).split()
assert len(HINDI_NUMS) == 100

WORD_TO_NUM: dict[str, int] = {w: i for i, w in enumerate(HINDI_NUMS)}
WORD_TO_NUM.update({
    # common spelling / dialect / STT variants
    "पांच": 5, "छः": 6, "छे": 6, "छै": 6, "नो": 9, "शुन्य": 0, "जीरो": 0, "ज़ीरो": 0,
    "पन्द्रह": 15, "सत्रा": 17, "अठ्ठारह": 18, "उन्नीस": 19, "बाइस": 22, "तेइस": 23,
    "सौ": 100, "एकसौ": 100,
    # romanised Hindi + English (code-switching)
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twenty": 20, "thirty": 30, "fifteen": 15,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhah": 6,
    "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "bees": 20, "tees": 30, "pandrah": 15,
})
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DIGIT_WORDS_HI = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").translate(DEV_DIGITS).lower()
    text = text.replace("़", "")  # drop nukta so ज़/ज match
    return re.sub(r"[।,.!?;:\"'()\-–]", " ", text)


WORD_TO_NUM_N = {norm(k).strip(): v for k, v in WORD_TO_NUM.items()}


def tokens(text: str) -> list[str]:
    return norm(text).split()


# ---------- numbers ----------

def extract_digits(text: str) -> str:
    """Concatenate every digit the speaker said, whether as numerals or number words.
    'एम पी चौदह शून्य शून्य 5' -> '14005'. Multi-digit words (चौदह) contribute their digits."""
    out = []
    for tok in tokens(text):
        if tok.isdigit():
            out.append(tok)
        elif tok in WORD_TO_NUM_N:
            out.append(str(WORD_TO_NUM_N[tok]))
        else:
            out.extend(re.findall(r"\d+", tok))
    return "".join(out)


def extract_number(text: str) -> int | None:
    """First standalone quantity in the utterance (for 'बीस दिन पहले' -> 20)."""
    for tok in tokens(text):
        if tok.isdigit():
            return int(tok)
        if tok in WORD_TO_NUM_N:
            return WORD_TO_NUM_N[tok]
    return None


def num_to_hindi(n: int) -> str:
    """Indian numbering in words: 3163 -> 'तीन हज़ार एक सौ तिरेसठ'. Used for speech so TTS never garbles amounts."""
    n = int(round(n))
    if n < 100:
        return HINDI_NUMS[n]
    parts = []
    for div, word in ((10_000_000, "करोड़"), (100_000, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        q, n = divmod(n, div)
        if q:
            parts.append(f"{num_to_hindi(q)} {word}")
    if n:
        parts.append(HINDI_NUMS[n])
    return " ".join(parts)


def rupees_hi(amount: float) -> str:
    r = int(amount)
    p = int(round((amount - r) * 100))
    s = f"{num_to_hindi(r)} रुपये"
    if p:
        s += f" {num_to_hindi(p)} पैसे"
    return s


def digits_spoken(d: str) -> str:
    """'14005' -> 'एक, चार, शून्य, शून्य, पाँच', read back slowly, digit by digit."""
    return ", ".join(DIGIT_WORDS_HI[int(c)] for c in d if c.isdigit())


# ---------- yes / no ----------

YES = {"हाँ", "हां", "हा", "हाँजी", "हांजी", "जी", "जी हाँ", "हओ", "हौ", "हव", "हो", "सही", "ठीक",
       "बिल्कुल", "बिलकुल", "करो", "दीजिए", "कीजिए", "करिए", "करदो", "yes", "haan", "ha", "han",
       "ji", "sahi", "ok", "okay", "ओके", "theek", "hau", "करदो", "चलेगा", "हम्म"}
NO = {"नहीं", "नही", "ना", "न", "नइ", "नई", "नईं", "मत", "गलत", "ग़लत", "no", "nahi", "nahin", "na",
      "galat", "नो", "नाहीं", "नको"}
YES_N = {norm(w).strip() for w in YES}
NO_N = {norm(w).strip() for w in NO}


def yes_no(text: str) -> bool | None:
    toks = tokens(text)
    if not toks:
        return None
    joined = " ".join(toks)
    has_no = any(t in NO_N for t in toks)
    has_yes = (any(t in YES_N for t in toks) or "सही है" in joined or "कर दो" in joined
               or "कर दे" in joined or "दर्ज कर" in joined)
    if has_no and not ("सही" in joined and "नहीं" not in joined):
        return False
    if has_yes:
        return True
    return None


# ---------- intents ----------

INTENT_PATTERNS = {
    "wages_unpaid": [
        r"पैस", r"पइस", r"पेमेंट", r"payment", r"भुगतान", r"भुगतन", r"मजदूरी", r"मजूरी", r"मजूरी",
        r"वेतन", r"तनखा", r"तनख्वाह", r"रुपय", r"रुपै", r"पगार", r"खाते में", r"खाता", r"नहीं आय",
        r"नई आय", r"नहीं मिल", r"नई मिल", r"नईं मिल", r"नइ मिल", r"नहीं आया", r"wage", r"paisa", r"paise",
        r"mazdoori", r"majdoori", r"बकाया",
    ],
    "work_not_given": [r"काम नहीं मिल", r"काम नई मिल", r"काम नहीं दिया", r"काम चाहिए", r"काम मांग",
                       r"काम माँग", r"रोजगार नहीं", r"kaam nahi", r"work not"],
    "status_check": [r"शिकायत का", r"शिकायत क्या", r"स्थिति", r"स्टेटस", r"status", r"पिछली शिकायत",
                     r"क्या हुआ", r"का भओ"],
}
DTMF_INTENT = {"1": "wages_unpaid", "2": "work_not_given", "3": "status_check"}


def intent(text: str) -> str | None:
    t = norm(text)
    # "work not given" must win over the generic "नहीं मिल" wage pattern
    for name in ("work_not_given", "status_check", "wages_unpaid"):
        if any(re.search(p, t) for p in INTENT_PATTERNS[name]):
            return name
    return None


def days_ago(text: str) -> int | None:
    t = norm(text)
    m = re.search(r"(\S+)\s*(दिन|din|day|days)", t)
    if m:
        w = m.group(1)
        if w.isdigit():
            return int(w)
        if w in WORD_TO_NUM_N:
            return WORD_TO_NUM_N[w]
    if re.search(r"एक\s*महीन|महीना|महीने|month", t):
        return 30
    return None


NO_CARD = [r"नहीं है", r"नई है", r"नइयां", r"नईयां", r"नहीं पता", r"पता नहीं", r"याद नहीं", r"खो ग",
           r"गुम", r"नहीं मालूम", r"don.?t have", r"nahi hai", r"नहीं", r"नई"]


def says_no_card(text: str) -> bool:
    t = norm(text)
    return any(re.search(p, t) for p in NO_CARD) and len(extract_digits(text)) < 4


# ---------- names ----------

FILLERS = {"मेरा", "मेरो", "नाम", "है", "हैं", "जी", "मैं", "हूँ", "हूं", "पिता", "पिताजी", "बाप", "बापू", "दादा",
           "का", "को", "के", "की", "गाँव", "गांव", "गाम", "ग्राम", "पंचायत", "से", "बोल", "रहा", "रही", "हम",
           "हमाओ", "हमारो", "हमारा", "उनका", "उनको", "श्री", "my", "name", "is", "father", "village", "मोरो",
           "रओ", "हते", "वाले", "रहने", "रहते", "बोलत", "ए", "हओ"}


def clean_name(text: str) -> str:
    return " ".join(t for t in tokens(text) if t not in FILLERS)


_TRANS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ं": "n",
    "ँ": "n", "ः": "", "्": "", "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh",
    "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ऋ": "ri", "ृ": "ri",
}


def phonetic(text: str) -> str:
    """Crude Devanagari/Latin -> phonetic key so 'सुखदेव', 'सुकदेव' and 'Sukhdev' land close together."""
    s = "".join(_TRANS.get(ch, ch) for ch in norm(text))
    s = re.sub(r"[^a-z]", "", s)
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("w", "v"), ("kh", "k"), ("gh", "g"),
                 ("chh", "ch"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("ph", "f"), ("sh", "s"),
                 ("z", "j"), ("q", "k")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s.rstrip("a") if len(s) > 3 else s


def name_similarity(a: str, b: str) -> float:
    pa, pb = phonetic(clean_name(a) or a), phonetic(b)
    if not pa or not pb:
        return 0.0
    return SequenceMatcher(None, pa, pb).ratio()
