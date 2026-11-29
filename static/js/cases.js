// Test cases: each one is a real record in the demo database, with the exact lines to say.
// The "Say this, or tap it" replies follow the selected case, all the way to the SMS.
const YES = [["हाँ", "Yes"]];
const FILE = [["हाँ, शिकायत दर्ज कर दो", "Yes, file the complaint"], ["नहीं", "No"]];
const CASES = [
  {
    id: "sukhdev", title: "Sukhdev", tag: "No job card · stuck at state",
    record: "सुखदेव, son of रामप्रसाद · Ganj village, Rajnagar block · job card MP-14-003-021-004/112",
    expect: "Found by name, owed ₹3,600 + delay compensation, money stuck at the state. Complaint goes to the Collector, then an SMS.",
    say: {
      PROBLEM: [["मैंने बीस दिन पहले काम किया था, अभी तक पैसा नहीं मिला", "I worked 20 days ago, still not paid"]],
      JOBCARD: [["कार्ड नहीं है", "I don't have my job card"]],
      NAME: [["सुखदेव", "Sukhdev (his name)"]], FATHER: [["रामप्रसाद", "Ramprasad (father)"]], VILLAGE: [["गंज", "Ganj (village)"]],
      PANCHAYAT: [["राजनगर", "Rajnagar (block)"]], CONFIRM_ID: YES, OFFER: FILE,
    },
  },
  {
    id: "kamla", title: "Kamla", tag: "Says job card number · stuck at Centre",
    record: "कमला, daughter of बलराम · Bamnaura village, Bada Malhera block · job card MP-14-006-011-002/31",
    expect: "HAQ reads the number back digit by digit. Money is stuck at the Centre, so the complaint goes to the Ministry via CPGRAMS, then an SMS. Keypad works too: 1400601100231 then #.",
    say: {
      PROBLEM: [["पेमेंट नहीं आया", "Payment hasn't come"]],
      JOBCARD: [["एक चार शून्य शून्य छह शून्य एक एक शून्य शून्य दो तीन एक", "Her job card number, digit by digit"]],
      CONFIRM_JC: YES, OFFER: FILE,
    },
  },
  {
    id: "rajjo", title: "Rajjo", tag: "Money bounced · bank problem",
    record: "रज्जो, daughter of हीरालाल · Sarani village, Buxwaha block · job card MP-14-007-015-003/88",
    expect: "Payment was rejected by the bank (account or Aadhaar mismatch). Complaint goes to the block Programme Officer, then an SMS.",
    say: {
      PROBLEM: [["मज़दूरी का पैसा खाते में नहीं आया", "My wages never reached my account"]],
      JOBCARD: [["कार्ड नहीं है", "I don't have my job card"]],
      NAME: [["रज्जो", "Rajjo"]], FATHER: [["हीरालाल", "Hiralal (father)"]], VILLAGE: [["सरानी", "Sarani (village)"]],
      CONFIRM_ID: YES, OFFER: FILE,
    },
  },
  {
    id: "gopal", title: "Gopal", tag: "Not late yet",
    record: "गोपाल, son of मुन्नालाल · Hatwa village, Nowgong block · job card MP-14-002-009-001/64",
    expect: "His 15-day deadline hasn't passed, so HAQ tells him the date to expect the money and does not file a complaint.",
    say: {
      PROBLEM: [["पैसा नहीं मिला अभी", "Haven't been paid yet"]],
      JOBCARD: [["कार्ड नहीं है", "I don't have my job card"]],
      NAME: [["गोपाल", "Gopal"]], FATHER: [["मुन्नालाल", "Munnalal (father)"]], VILLAGE: [["हटवा", "Hatwa (village)"]],
      CONFIRM_ID: YES,
    },
  },
  {
    id: "bhagwati", title: "Bhagwati", tag: "Already paid",
    record: "भगवती, daughter of किशनलाल · Pipariya village, Bijawar block · job card MP-14-006-020-004/19",
    expect: "All her wages are paid. HAQ says so and tells her to update her bank passbook. No complaint.",
    say: {
      PROBLEM: [["पैसा नहीं मिला", "I wasn't paid"]],
      JOBCARD: [["कार्ड नहीं है", "I don't have my job card"]],
      NAME: [["भगवती", "Bhagwati"]], FATHER: [["किशनलाल", "Kishanlal (father)"]], VILLAGE: [["पिपरिया", "Pipariya (village)"]],
      CONFIRM_ID: YES,
    },
  },
  {
    id: "noisy", title: "Noisy line", tag: "Misheard twice → volunteer",
    record: "Any caller on a bad line",
    expect: "HAQ asks again with a keypad option. Misheard a second time, it keeps the recording and puts the call in the volunteer queue. It never guesses.",
    say: { PROBLEM: [["अं… वो… क्या…", "(mumbling, unclear)"]] },
  },
  {
    id: "nowork", title: "No work given", tag: "Asked for work → volunteer",
    record: "Any caller who asked for work",
    expect: "HAQ explains the 15-day work guarantee and routes the call to a volunteer to register the demand.",
    say: { PROBLEM: [["काम माँगा था पर काम नहीं मिला", "I asked for work but didn't get any"]] },
  },
];
