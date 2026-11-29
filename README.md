<div align="center">

# हक़ · HAQ

### Sukhdev dug a pond. The government owes him ₹3,630.<br>He can't read the law that says so.

**So we gave the law a phone number.** One missed call, a few minutes of Bundeli, and a legal complaint is filed in his name.

[![Voice first](https://img.shields.io/badge/input-voice%20first-d9480f?style=for-the-badge)](#try-it-in-60-seconds)
[![Hindi + Bundeli](https://img.shields.io/badge/speaks-Hindi%20%2B%20Bundeli-7c3aed?style=for-the-badge)](#one-call-start-to-finish)
[![No keys needed](https://img.shields.io/badge/docker%20compose%20up-no%20keys%20needed-16a34a?style=for-the-badge)](#try-it-in-60-seconds)

**[🟢 Try it live](https://haq-ssvw.onrender.com)** · **[▶ Watch the 3-minute demo](https://youtu.be/REPLACE_WITH_VIDEO_ID)**

<img src="docs/demo.gif" alt="A full HAQ call: the worker speaks Hindi, HAQ finds his record, works out ₹3,630.60 owed, files the grievance and sends an SMS" width="860">

</div>

---

## The problem, in three numbers

| **15 days** | **95%** | **48%** |
|:---:|:---:|:---:|
| The legal deadline to pay a rural job-guarantee worker. After that, he is owed **0.05% extra per day**. | of rejected delay-compensation claims are marked *"compensation not due"*. | of rural women in Chhatarpur can read. The rules, forms and dashboard are all written. |

The barrier isn't typing. It's literacy. So HAQ has no app, no form and no screen. **It's a phone number.**

## One call, start to finish

> **Worker:** मैंने बीस दिन पहले काम किया था, पैसा नहीं मिला। *(I worked 20 days ago and haven't been paid.)*
>
> **HAQ:** आपने तालाब खुदाई में बारह दिन काम किया... आपकी मज़दूरी तीन हज़ार छह सौ रुपये बनती है। सत्रह दिन की देरी हो चुकी है। आपका देरी मुआवज़ा तीस रुपये साठ पैसे बनता है। *(You worked 12 days on the pond. You're owed ₹3,600. It's 17 days late. Your delay compensation is ₹30.60.)*
>
> **HAQ:** आपका पैसा राज्य स्तर पर अटका है। क्या मैं शिकायत दर्ज कर दूँ? *(Your money is stuck at the state level. Shall I file a complaint?)*
>
> **Worker:** हाँ। *(Yes.)*
>
> **HAQ:** आपका शिकायत नंबर है: दो, नौ, नौ, तीन, शून्य, छह... *(Your complaint number is 2, 9, 9, 3, 0, 6...)* ✉ *SMS sent.*

**📞 Missed call** → **🗣 Speak in your own words** → **🔎 Found by name, father and village** → **✅ Confirmed digit by digit** → **₹ Owed + compensation, worked out** → **📄 Grievance filed to the right officer** → **✉ Reference by SMS** → **🔁 Call again to hear the status**

Every case also lands, anonymised, on a public **map of where the scheme is failing**, block by block.

## Try it in 60 seconds

**Live:** https://haq-ssvw.onrender.com (no install). Or run it yourself:

```bash
docker compose up --build
```

1. Open **http://localhost:8000** (Chrome is best) and allow the microphone.
2. **Follow the orange pointer.** It sits on the exact button to click next: **Call** → **Answer** → speak (or tap the suggested Hindi reply) → **Ops** → your complaint → *Payment order signed* → **Call** again to hear HAQ read the update.
3. Don't speak Hindi? Every turn shows a **"Say this, or tap it"** reply, so anyone can finish the call. Lost? Click **? Show me how**.

## Test cases (pick one in the app, then say or tap the lines)

Every case is a real record in the demo database. Each turn shows a **"Say this, or tap it"** reply.

| # | Case | Say (in order) | What happens |
|---|---|---|---|
| 1 | **Sukhdev**, no job card | *मैंने बीस दिन पहले काम किया था, पैसा नहीं मिला* → *कार्ड नहीं है* → *सुखदेव* → *रामप्रसाद* → *गंज* → *हाँ* → *हाँ* | Found by name. ₹3,600 + delay compensation. Stuck at **state** → complaint to the Collector → **SMS** |
| 2 | **Kamla**, says her card number | *पेमेंट नहीं आया* → *एक चार शून्य शून्य छह शून्य एक एक शून्य शून्य दो तीन एक* (or keypad `1400601100231#`) → *हाँ* → *हाँ* | Number read back digit by digit. Stuck at **Centre** → complaint via CPGRAMS → **SMS** |
| 3 | **Rajjo**, money bounced | *मज़दूरी का पैसा खाते में नहीं आया* → *कार्ड नहीं है* → *रज्जो* → *हीरालाल* → *सरानी* → *हाँ* → *हाँ* | **Bank/Aadhaar** rejection → complaint to the block officer → **SMS** |
| 4 | **Gopal**, not late yet | *पैसा नहीं मिला अभी* → *कार्ड नहीं है* → *गोपाल* → *मुन्नालाल* → *हटवा* → *हाँ* | Deadline not passed: HAQ gives the due date, **no complaint** |
| 5 | **Bhagwati**, already paid | *पैसा नहीं मिला* → *कार्ड नहीं है* → *भगवती* → *किशनलाल* → *पिपरिया* → *हाँ* | **All wages paid**, nothing to file |
| 6 | **Noisy line** | mumble twice | Asks again with a keypad menu, then **hands over to a human volunteer** with the recording |
| 7 | **No work given** | *काम माँगा था पर काम नहीं मिला* | Explains the 15-day work guarantee → **volunteer queue** |

**Follow-up:** after case 1, 2 or 3, open **Ops → Grievances**, set a new status, and call again on the same case. HAQ reads the update in Hindi.

## It never guesses about someone's money

- **🔢 Read-back:** job card numbers and amounts are read back digit by digit, and nothing moves without a *हाँ* or a press of 1.
- **📶 Noisy line:** HAQ asks again and offers keypad options (1 / 2 / 3).
- **🙋 Misheard twice:** the recording is kept and a **human volunteer calls back**.
- **🧮 Money is calculated by plain code you can read**, never by AI ([`app/rules.py`](app/rules.py)).
- **🔒 The public map** stores only block, delay and stuck level. No names, phones or job cards.

## Under the hood

| Layer | Default (free, no keys) | With a key in `.env` |
|---|---|---|
| Speech in | Chrome Web Speech, `hi-IN` | **Sarvam saaras:v4**: Indian accents, code-mixing, auto language detection |
| Voice out | Browser Hindi voice | **Sarvam bulbul:v3** |
| Understanding | Built-in Hindi / Bundeli / Hinglish rules | + **Sarvam-105B** (same free key) or **Claude** fallback for heavy dialect |
| Law engine | VB-G RAM G: ₹300/day, 15-day deadline, 0.05%/day compensation | same |

FastAPI · SQLite · plain JS (no build step) · Docker Compose · 13 tests (`docker compose exec haq python -m pytest -q`). The conversation engine is independent of the phone line, so the same code runs behind a real Exotel or Plivo number.

**Simulated in this prototype:** the phone line (a browser "feature phone"), the scheme dashboard (synthetic data with the real shape; every person is fictional), and grievance and SMS delivery (mock adapters). Every other step shown is real code.

<div align="center">

**आपका हक़, आपकी आवाज़ में।** *Your right, in your own voice.*

</div>
