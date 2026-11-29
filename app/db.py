"""SQLite store + deterministic synthetic seed data.

The scheme's public MIS (nrega.nic.in successor dashboard) is mirrored here by a
synthetic dataset with the same shape: job cards, muster rolls and Fund Transfer
Order (FTO) stages. All seeded people are fictional. Swap `DashboardSource` in
lookup.py for a live scraper/API in production.
"""
import json
import random
import sqlite3
import threading
from datetime import timedelta

from . import config

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS workers (
  id INTEGER PRIMARY KEY, jobcard TEXT UNIQUE, jobcard_digits TEXT,
  name_hi TEXT, name_en TEXT, father_hi TEXT, father_en TEXT,
  village_hi TEXT, village_en TEXT, panchayat_hi TEXT, panchayat_en TEXT,
  block_hi TEXT, block_en TEXT, phone TEXT);
CREATE TABLE IF NOT EXISTS musters (
  id INTEGER PRIMARY KEY, worker_id INTEGER, muster_no TEXT, work_name TEXT, work_name_en TEXT,
  start_date TEXT, end_date TEXT, days_worked INTEGER, wage_rate INTEGER, stage TEXT);
CREATE TABLE IF NOT EXISTS grievances (
  id INTEGER PRIMARY KEY, ref TEXT UNIQUE, channel_ref TEXT, worker_id INTEGER, phone TEXT,
  block_en TEXT, stage TEXT, stage_level TEXT, authority TEXT, channel TEXT,
  wages_owed REAL, compensation REAL, days_late INTEGER, draft TEXT,
  status TEXT, status_hi TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS map_events (
  id INTEGER PRIMARY KEY, block_en TEXT, issue TEXT, stage_level TEXT, days_late INTEGER,
  amount_bucket TEXT, week TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS escalations (
  id INTEGER PRIMARY KEY, phone TEXT, reason TEXT, state TEXT, transcript TEXT,
  recording TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sms (
  id INTEGER PRIMARY KEY, phone TEXT, body TEXT, created_at TEXT);
"""

BLOCKS = [
    # (english, hindi, lat, lon, weight of failures in seed data)
    ("Chhatarpur", "छतरपुर", 24.917, 79.588, 1.0),
    ("Nowgong", "नौगांव", 25.058, 79.442, 0.8),
    ("Rajnagar", "राजनगर", 24.889, 79.912, 1.4),
    ("Lavkush Nagar", "लवकुशनगर", 25.130, 80.030, 1.2),
    ("Barigarh", "बारीगढ़", 25.200, 80.100, 1.1),
    ("Bada Malhera", "बड़ामलहरा", 24.560, 79.300, 1.3),
    ("Bijawar", "बिजावर", 24.627, 79.497, 0.9),
    ("Buxwaha", "बक्सवाहा", 24.252, 79.288, 1.6),
]
BLOCK_COORDS = {b[0]: (b[2], b[3]) for b in BLOCKS}

FIRST = [("राम", "Ram"), ("सुरेश", "Suresh"), ("मुकेश", "Mukesh"), ("कमला", "Kamla"), ("गीता", "Geeta"),
         ("हरि", "Hari"), ("बबलू", "Bablu"), ("मुन्नी", "Munni"), ("रामबाई", "Rambai"), ("लखन", "Lakhan"),
         ("कल्लू", "Kallu"), ("सीता", "Sita"), ("भगवानदास", "Bhagwandas"), ("राजू", "Raju"),
         ("पार्वती", "Parvati"), ("मनोज", "Manoj"), ("धनीराम", "Dhaniram"), ("फूलवती", "Phoolvati"),
         ("गोविंद", "Govind"), ("शांति", "Shanti"), ("बृजेश", "Brijesh"), ("रामकली", "Ramkali")]
FATHERS = [("हल्ले", "Halle"), ("मोहन", "Mohan"), ("बलराम", "Balram"), ("किशोरी", "Kishori"),
           ("परमलाल", "Paramlal"), ("छोटेलाल", "Chhotelal"), ("घसीटा", "Ghasita"), ("नंदू", "Nandu"),
           ("रामचरण", "Ramcharan"), ("दयाराम", "Dayaram"), ("भैयालाल", "Bhaiyalal")]
VILLAGES = [("खजरी", "Khajri"), ("बरा", "Bara"), ("सिंहपुर", "Singhpur"), ("पिपरिया", "Pipariya"),
            ("कुर्राहा", "Kurraha"), ("ढिलापुर", "Dhilapur"), ("मउखेड़ा", "Maukheda"), ("चंदला खुर्द", "Chandla Khurd"),
            ("बमनौरा", "Bamnaura"), ("सरानी", "Sarani"), ("टिकरी", "Tikri"), ("हटवा", "Hatwa")]
WORKS = [("तालाब खुदाई", "Pond excavation"), ("खेत तालाब", "Farm pond"), ("मेड़ बंधान", "Field bunding"),
         ("सड़क मुरम", "Gravel road"), ("कुआँ निर्माण", "Well construction"), ("नाला सफाई", "Drain desilting"),
         ("पौधारोपण", "Plantation")]
STAGE_WEIGHTS = [("fto_second_sign", 30), ("centre_pending", 30), ("fto_first_sign", 12),
                 ("muster_pending", 8), ("bank_rejected", 10), ("paid", 25)]

DEMO_PHONE = "9876500001"  # Sukdev's phone in the simulator


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        if not _conn.execute("SELECT 1 FROM workers LIMIT 1").fetchone():
            _seed(_conn)
        _ensure_demo_cases(_conn)
    return _conn


def q(sql: str, args=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def x(sql: str, args=()) -> int:
    with _lock:
        c = conn()
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid


def _jc(block_idx: int, gp: int, vil: int, fam: int) -> str:
    return f"MP-14-{block_idx + 1:03d}-{gp:03d}-{vil:03d}/{fam}"


def _seed(c: sqlite3.Connection):
    rng = random.Random(42)
    today = config.today()

    def add_worker(jc, name, father, village, panchayat, block, phone=None):
        cur = c.execute(
            "INSERT INTO workers (jobcard, jobcard_digits, name_hi, name_en, father_hi, father_en, village_hi,"
            " village_en, panchayat_hi, panchayat_en, block_hi, block_en, phone) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (jc, "".join(ch for ch in jc if ch.isdigit()), name[0], name[1], father[0], father[1],
             village[0], village[1], panchayat[0], panchayat[1], block[1], block[0], phone))
        return cur.lastrowid

    def add_muster(wid, work, start_ago, days, stage, no):
        start = today - timedelta(days=start_ago)
        end = start + timedelta(days=13)
        c.execute("INSERT INTO musters (worker_id, muster_no, work_name, work_name_en, start_date, end_date,"
                  " days_worked, wage_rate, stage) VALUES (?,?,?,?,?,?,?,?,?)",
                  (wid, no, work[0], work[1], start.isoformat(), end.isoformat(), days, config.WAGE_RATE, stage))

    # --- The demo worker: Sukdev, 52, Rajnagar block. Dug a pond ~a month ago, unpaid. ---
    raj = BLOCKS[2]
    sid = add_worker("MP-14-003-021-004/112", ("सुखदेव", "Sukhdev"), ("रामप्रसाद", "Ramprasad"),
                     ("गंज", "Ganj"), ("गंज", "Ganj"), raj, DEMO_PHONE)
    add_muster(sid, ("तालाब खुदाई", "Pond excavation"), 45, 12, "fto_second_sign", "MR-2611-4471")
    add_muster(sid, ("मेड़ बंधान", "Field bunding"), 110, 10, "paid", "MR-2608-2290")

    # A namesake in another village so the lookup has to disambiguate by father/village.
    sid2 = add_worker("MP-14-008-004-002/57", ("सुखदेव", "Sukhdev"), ("घसीटा", "Ghasita"),
                      ("टिकरी", "Tikri"), ("टिकरी", "Tikri"), BLOCKS[7], "9876500002")
    add_muster(sid2, ("नाला सफाई", "Drain desilting"), 40, 8, "centre_pending", "MR-2611-5120")

    # A worker whose money is stuck at the Centre (useful second demo).
    kid = add_worker("MP-14-006-011-002/31", ("कमला", "Kamla"), ("बलराम", "Balram"),
                     ("बमनौरा", "Bamnaura"), ("बमनौरा", "Bamnaura"), BLOCKS[5], "9876500003")
    add_muster(kid, ("खेत तालाब", "Farm pond"), 52, 14, "centre_pending", "MR-2610-3381")

    stages, weights = zip(*STAGE_WEIGHTS)
    for i in range(320):
        bi = rng.randrange(len(BLOCKS))
        name, father, vil = rng.choice(FIRST), rng.choice(FATHERS), rng.choice(VILLAGES)
        wid = add_worker(_jc(bi, rng.randint(1, 40), rng.randint(1, 9), rng.randint(1, 400) + i * 1000),
                         name, father, vil, vil, BLOCKS[bi])
        for m in range(rng.randint(1, 2)):
            add_muster(wid, rng.choice(WORKS), rng.randint(25, 120), rng.randint(5, 14),
                       rng.choices(stages, weights)[0], f"MR-{rng.randint(1000, 9999)}")

    # Historical anonymised map events (labelled source='seed' so they're distinguishable).
    level = {"fto_second_sign": "state", "fto_first_sign": "state", "muster_pending": "panchayat",
             "centre_pending": "centre", "bank_rejected": "bank"}
    for _ in range(420):
        b = rng.choices(BLOCKS, [bb[4] for bb in BLOCKS])[0]
        st = rng.choices(list(level), [30, 12, 8, 34, 10])[0]
        late = int(rng.triangular(1, 90, 18))
        wk = (today - timedelta(days=rng.randint(0, 180))).strftime("%G-W%V")
        c.execute("INSERT INTO map_events (block_en, issue, stage_level, days_late, amount_bucket, week, source)"
                  " VALUES (?,?,?,?,?,?, 'seed')",
                  (b[0], rng.choices(["wages_unpaid", "work_not_given"], [9, 1])[0], level[st], late,
                   rng.choice(["<2k", "2k-5k", ">5k"]), wk))
    c.commit()


def _ensure_demo_cases(c: sqlite3.Connection):
    """Fixed test-case workers shown in the simulator's "Test cases" panel.
    Idempotent: added on every boot if missing, so existing databases get them too."""
    today = config.today()
    cases = [
        # (jobcard, name, father, village, block index, phone, muster: (work, days_ago_start, days, stage))
        ("MP-14-007-015-003/88", ("रज्जो", "Rajjo"), ("हीरालाल", "Hiralal"), ("सरानी", "Sarani"), 7, "9876500004",
         (("मेड़ बंधान", "Field bunding"), 50, 10, "bank_rejected")),
        ("MP-14-002-009-001/64", ("गोपाल", "Gopal"), ("मुन्नालाल", "Munnalal"), ("हटवा", "Hatwa"), 1, "9876500005",
         (("कुआँ निर्माण", "Well construction"), 19, 11, "fto_first_sign")),
        ("MP-14-006-020-004/19", ("भगवती", "Bhagwati"), ("किशनलाल", "Kishanlal"), ("पिपरिया", "Pipariya"), 6, "9876500006",
         (("पौधारोपण", "Plantation"), 70, 9, "paid")),
    ]
    for jc, name, father, village, bi, phone, (work, ago, days, stage) in cases:
        if c.execute("SELECT 1 FROM workers WHERE jobcard=?", (jc,)).fetchone():
            continue
        b = BLOCKS[bi]
        cur = c.execute(
            "INSERT INTO workers (jobcard, jobcard_digits, name_hi, name_en, father_hi, father_en, village_hi,"
            " village_en, panchayat_hi, panchayat_en, block_hi, block_en, phone) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (jc, "".join(ch for ch in jc if ch.isdigit()), name[0], name[1], father[0], father[1],
             village[0], village[1], village[0], village[1], b[1], b[0], phone))
        start = today - timedelta(days=ago)
        c.execute("INSERT INTO musters (worker_id, muster_no, work_name, work_name_en, start_date, end_date,"
                  " days_worked, wage_rate, stage) VALUES (?,?,?,?,?,?,?,?,?)",
                  (cur.lastrowid, f"MR-DEMO-{jc[-2:]}", work[0], work[1], start.isoformat(),
                   (start + timedelta(days=13)).isoformat(), days, config.WAGE_RATE, stage))
    c.commit()


def log_sms(phone: str, body: str, ts: str):
    x("INSERT INTO sms (phone, body, created_at) VALUES (?,?,?)", (phone, body, ts))


def add_escalation(phone, reason, state, transcript, recording, ts) -> int:
    return x("INSERT INTO escalations (phone, reason, state, transcript, recording, status, created_at)"
             " VALUES (?,?,?,?,?, 'open', ?)", (phone, reason, state, json.dumps(transcript, ensure_ascii=False),
                                                recording, ts))
