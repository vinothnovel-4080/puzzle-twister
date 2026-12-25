"""Content for the quiz reels (flags, countries, what's missing, fact tables, unscramble).
Stdlib only: gen_trends.py uses it to plan, quiz.py to draw.

Figures: World Bank API. Population SP.POP.TOTL (2024), land area AG.LND.TOTL.K2 (2022, sq km).
"""
import math, random

LEVELS = ["EASY", "MEDIUM", "HARD", "EXPERT", "IMPOSSIBLE"]

# (title, hook, [(flag code, right answer, wrong, wrong) from easy to impossible])
FLAG_SETS = [
    ("GUESS THE FLAG", "Can you get five out of five? The last one is almost impossible!",
     [("CA", "Canada", "Austria", "Denmark"), ("KR", "South Korea", "Japan", "Mongolia"),
      ("KE", "Kenya", "Ghana", "Uganda"), ("BT", "Bhutan", "Wales", "Nepal"),
      ("KI", "Kiribati", "Tuvalu", "Palau")]),
    ("TRICKY FLAGS", "These flags all have a look-alike! Can you get five out of five?",
     [("IT", "Italy", "Ireland", "Hungary"), ("IE", "Ireland", "Italy", "Ivory Coast"),
      ("NZ", "New Zealand", "Australia", "Fiji"), ("SI", "Slovenia", "Slovakia", "Russia"),
      ("SN", "Senegal", "Mali", "Guinea")]),
    ("ANIMAL FLAGS", "There's an animal on every one of these flags! Can you name all five countries?",
     [("LK", "Sri Lanka", "India", "Thailand"), ("MX", "Mexico", "Italy", "Portugal"),
      ("UG", "Uganda", "Kenya", "Ghana"), ("PG", "Papua New Guinea", "Fiji", "Vanuatu"),
      ("DM", "Dominica", "Jamaica", "Grenada")]),
    ("ISLAND FLAGS", "Five islands, five flags! Can you name them all?",
     [("JP", "Japan", "Philippines", "Indonesia"), ("JM", "Jamaica", "Cuba", "Bahamas"),
      ("MV", "Maldives", "Mauritius", "Sri Lanka"), ("SC", "Seychelles", "Madagascar", "Comoros"),
      ("NR", "Nauru", "Tonga", "Samoa")]),
    ("ASIAN FLAGS", "How well do you know Asia? Five flags, and the last one is almost impossible!",
     [("IN", "India", "Iran", "Bangladesh"), ("VN", "Vietnam", "China", "North Korea"),
      ("KH", "Cambodia", "Laos", "Thailand"), ("KZ", "Kazakhstan", "Uzbekistan", "Mongolia"),
      ("TL", "Timor-Leste", "Brunei", "Bhutan")]),
    ("AFRICAN FLAGS", "How well do you know Africa? Five flags, and the last one is almost impossible!",
     [("ZA", "South Africa", "Kenya", "Egypt"), ("NG", "Nigeria", "Ghana", "Algeria"),
      ("GH", "Ghana", "Ethiopia", "Cameroon"), ("MZ", "Mozambique", "Angola", "Zambia"),
      ("LS", "Lesotho", "Eswatini", "Botswana")]),
    ("EUROPE FLAGS", "How well do you know Europe? Five flags, and they get harder every time!",
     [("FR", "France", "Belgium", "Spain"), ("GR", "Greece", "Finland", "Cyprus"),
      ("HR", "Croatia", "Serbia", "Slovenia"), ("MK", "North Macedonia", "Montenegro", "Albania"),
      ("LI", "Liechtenstein", "Andorra", "San Marino")]),
    ("AMERICAS FLAGS", "North or south? Five flags from the Americas. Can you name them all?",
     [("BR", "Brazil", "Colombia", "Argentina"), ("AR", "Argentina", "Honduras", "Guatemala"),
      ("UY", "Uruguay", "Paraguay", "Chile"), ("BZ", "Belize", "Haiti", "Costa Rica"),
      ("SR", "Suriname", "Guyana", "Bolivia")]),
    # added 25 Dec for the daily flag quiz
    ("FLAGS WITH A CROSS", "There's a cross on every one of these flags! Can you name all five countries?",
     [("CH", "Switzerland", "Denmark", "Austria"), ("SE", "Sweden", "Finland", "Iceland"),
      ("NO", "Norway", "Iceland", "Denmark"), ("GE", "Georgia", "England", "Malta"),
      ("TO", "Tonga", "Samoa", "Fiji")]),
    ("STAR FLAGS", "There's at least one star on every flag! Can you get five out of five?",
     [("US", "United States", "Liberia", "Malaysia"), ("CU", "Cuba", "Chile", "Panama"),
      ("SO", "Somalia", "Vietnam", "Djibouti"), ("BI", "Burundi", "Togo", "Rwanda"),
      ("FM", "Micronesia", "Tuvalu", "Palau")]),
    ("MIDDLE EAST FLAGS", "How well do you know the Middle East? Five flags, and they get harder every time!",
     [("SA", "Saudi Arabia", "Pakistan", "Iran"), ("AE", "UAE", "Kuwait", "Iraq"),
      ("QA", "Qatar", "Bahrain", "Lebanon"), ("JO", "Jordan", "Syria", "Kuwait"),
      ("OM", "Oman", "Yemen", "Iran")]),
    ("CARIBBEAN FLAGS", "Beaches, sunshine, and five tricky flags! How many can you name?",
     [("DO", "Dominican Republic", "Cuba", "Haiti"), ("TT", "Trinidad and Tobago", "Jamaica", "Haiti"),
      ("BB", "Barbados", "Bahamas", "Grenada"), ("LC", "Saint Lucia", "Barbados", "Bahamas"),
      ("KN", "Saint Kitts and Nevis", "Antigua and Barbuda", "Dominica")]),
    ("THREE STRIPES", "Three stripes, and nothing else! Can you tell these five flags apart?",
     [("DE", "Germany", "Belgium", "Austria"), ("NL", "Netherlands", "France", "Hungary"),
      ("BG", "Bulgaria", "Hungary", "Italy"), ("AM", "Armenia", "Colombia", "Lithuania"),
      ("GA", "Gabon", "Sierra Leone", "Guinea")]),
    ("SUN AND MOON FLAGS", "There's a sun or a moon on every one of these flags! Can you name all five countries?",
     [("TR", "Turkey", "Tunisia", "Azerbaijan"), ("MY", "Malaysia", "Indonesia", "Pakistan"),
      ("PH", "Philippines", "Nepal", "Bangladesh"), ("NA", "Namibia", "Tanzania", "Rwanda"),
      ("KG", "Kyrgyzstan", "Kazakhstan", "Mongolia")]),
    ("TINY COUNTRIES", "Tiny countries, tricky flags! Can you get five out of five?",
     [("SG", "Singapore", "Indonesia", "Monaco"), ("MT", "Malta", "Poland", "Monaco"),
      ("AD", "Andorra", "Moldova", "Romania"), ("SM", "San Marino", "Slovenia", "Monaco"),
      ("TV", "Tuvalu", "Fiji", "Palau")]),
    ("UNUSUAL FLAGS", "No other flags look like these! Can you name all five countries?",
     [("NP", "Nepal", "Bhutan", "Switzerland"), ("CY", "Cyprus", "Kosovo", "Malta"),
      ("AL", "Albania", "Montenegro", "Serbia"), ("SZ", "Eswatini", "Kenya", "Lesotho"),
      ("BN", "Brunei", "Thailand", "Bhutan")]),
]

# code: (name on screen, people, land sq km)
COUNTRIES = {
    "US": ("USA", 340003797, 9147420), "IN": ("India", 1450935791, 2973190), "CN": ("China", 1408975000, 9388210),
    "BR": ("Brazil", 211998573, 8358140), "RU": ("Russia", 143669648, 16376870), "JP": ("Japan", 123975371, 364500),
    "MX": ("Mexico", 130861007, 1943950), "DE": ("Germany", 83516593, 349360), "FR": ("France", 68775952, 538950),
    "GB": ("UK", 69281000, 241930), "IT": ("Italy", 58957347, 295720), "ES": ("Spain", 48873996, 499714),
    "CA": ("Canada", 41262329, 8788700), "AU": ("Australia", 27194286, 7692020), "NG": ("Nigeria", 232679478, 910770),
    "ET": ("Ethiopia", 132059767, 1122480), "EG": ("Egypt", 116538258, 995450), "ZA": ("South Africa", 64007187, 1213090),
    "KE": ("Kenya", 56432944, 580876), "UG": ("Uganda", 50015092, 200520), "TZ": ("Tanzania", 68560157, 884000),
    "DZ": ("Algeria", 46814308, 2381740), "ID": ("Indonesia", 283487931, 1892556), "PK": ("Pakistan", 251269164, 770880),
    "BD": ("Bangladesh", 173562364, 130170), "PH": ("Philippines", 115843670, 298170), "VN": ("Vietnam", 100987686, 313429),
    "TH": ("Thailand", 71668011, 510890), "KR": ("South Korea", 51751065, 97600), "TR": ("Turkey", 85518661, 769630),
    "SA": ("Saudi Arabia", 35300280, 2149690), "IQ": ("Iraq", 46042015, 434130), "PL": ("Poland", 36559233, 306090),
    "AR": ("Argentina", 45696159, 2736690), "CO": ("Colombia", 52886363, 1109500), "PE": ("Peru", 34217848, 1280000),
    "CL": ("Chile", 19764771, 742915), "NP": ("Nepal", 29651054, 143350), "LK": ("Sri Lanka", 21916000, 61860),
    "MY": ("Malaysia", 35557673, 328550), "KZ": ("Kazakhstan", 20592571, 2699700), "MN": ("Mongolia", 3534503, 1557510),
    "NO": ("Norway", 5572272, 364270), "SE": ("Sweden", 10569709, 407280), "FI": ("Finland", 5619911, 303948),
    "NZ": ("New Zealand", 5290000, 263310), "CD": ("DR Congo", 109276265, 2267050), "MG": ("Madagascar", 31964956, 581800),
    "MZ": ("Mozambique", 34631766, 786380), "GH": ("Ghana", 34427414, 227533), "MA": ("Morocco", 38081173, 446300),
    "PT": ("Portugal", 11295785, 91606), "GR": ("Greece", 10374050, 128900), "NL": ("Netherlands", 17993485, 33670),
    "BE": ("Belgium", 11850296, 30494),
}
SPOKEN = {"USA": "The United States", "UK": "The United Kingdom", "DR Congo": "The Democratic Republic of Congo"}
# Hand-picked rounds for the first reels: easy first, then answers people don't expect.
HIGHER_SETS = [
    ("people", [("IN", "US"), ("JP", "MX"), ("DE", "ET"), ("UG", "CA"), ("RU", "BD")]),
    ("land", [("AU", "IN"), ("ES", "MG"), ("KZ", "MX"), ("DZ", "SA"), ("GB", "JP")]),
    ("people", [("CN", "BR"), ("AU", "NP"), ("PK", "RU"), ("IT", "TZ"), ("DE", "CD")]),
]

THINGS = {  # emoji: what the voice calls it
    "MIXED": {"🍎": "apple", "🚗": "car", "🎸": "guitar", "🐶": "dog", "⚽": "football", "🎁": "gift", "🍕": "pizza",
              "🚀": "rocket", "🐢": "turtle", "🌵": "cactus", "🎈": "balloon", "👑": "crown", "🍦": "ice cream",
              "🔑": "key", "🐝": "bee", "🍓": "strawberry", "⏰": "alarm clock", "🦋": "butterfly",
              "🎧": "headphones", "🍩": "doughnut", "🌙": "moon", "🏀": "basketball", "🐙": "octopus",
              "🎩": "top hat", "🚲": "bicycle", "💎": "diamond", "🥕": "carrot", "📷": "camera", "🔨": "hammer",
              "🎲": "dice", "🧦": "socks", "⚓": "anchor", "🎺": "trumpet", "🔦": "torch", "🧲": "magnet"},
    "ANIMALS": {"🐶": "dog", "🐱": "cat", "🐸": "frog", "🐼": "panda", "🦁": "lion", "🐙": "octopus", "🐢": "turtle",
                "🦋": "butterfly", "🐧": "penguin", "🐘": "elephant", "🦒": "giraffe", "🐬": "dolphin", "🦀": "crab",
                "🐝": "bee", "🦉": "owl", "🐍": "snake", "🐷": "pig", "🦊": "fox", "🐰": "rabbit", "🦓": "zebra",
                "🐵": "monkey", "🦜": "parrot", "🐊": "crocodile", "🐌": "snail", "🦈": "shark", "🐞": "ladybird"},
    "FOOD": {"🍎": "apple", "🍕": "pizza", "🍩": "doughnut", "🍓": "strawberry", "🥕": "carrot", "🍔": "burger",
             "🌮": "taco", "🍉": "watermelon", "🍌": "banana", "🧀": "cheese", "🍇": "grapes", "🥑": "avocado",
             "🍪": "cookie", "🍿": "popcorn", "🥚": "egg", "🍍": "pineapple", "🥦": "broccoli", "🍦": "ice cream",
             "🌽": "corn", "🍒": "cherries", "🥐": "croissant", "🍫": "chocolate", "🍄": "mushroom", "🥥": "coconut"},
}
PLURAL = {"headphones", "socks", "grapes", "cherries", "dice"}
THEMES = ["MIXED", "ANIMALS", "FOOD"]
MISSING_FIRST = [(["🍎", "🚗", "🎸", "🐶", "⚽", "🎁"], "🎸"),   # the sample that was approved
                 (["🍕", "🚀", "🐢", "🌵", "🎈", "👑", "🍦", "🔑", "🐝"], "👑"),
                 (["🍓", "⏰", "🦋", "🎧", "🍩", "🌙", "🏀", "🐙", "🎩", "🚲", "💎", "🥕"], "🎩")]


# ---- fact tables and unscramble (drawn by quiz.facts / quiz.unscramble) ----
# (name, title, subtitle, answer column, hook, rows easy to hard: (clue, emoji or flag code, answer))
# Each set is a new topic; an answer is drawn as an emoji, or as a flag when it is a 2-letter code.
FACT_SETS = {}
FACTS = ("AMAZING ANIMALS", "Can you name all twelve?", [   # the first sample
    ("Black and white stripes", "🦓", "Zebra"),
    ("Biggest land animal", "🐘", "Elephant"),
    ("Tallest animal in the world", "🦒", "Giraffe"),
    ("Carries its baby in a pouch", "🦘", "Kangaroo"),
    ("Makes honey", "🐝", "Bee"),
    ("Stores fat in its hump", "🐫", "Camel"),
    ("A bird that can't fly but swims", "🐧", "Penguin"),
    ("The only mammal that can truly fly", "🦇", "Bat"),
    ("Turns its head almost all the way round", "🦉", "Owl"),
    ("Has three hearts", "🐙", "Octopus"),
    ("Has fingerprints like humans", "🐨", "Koala"),
    ("Holds hands while it sleeps", "🦦", "Sea otter"),
])
FACT_SETS["facts"] = ("facts", FACTS[0], FACTS[1], "ANIMAL", "Twelve animal facts. Can you name them all before they're revealed?", FACTS[2])
FACT_SETS["facts_food"] = ("facts_food", "FOOD FACTS", "Which food is it?", "FOOD",
    "Twelve food facts, from easy to tricky. Name each food before it's revealed!", [
    ("Monkeys love this yellow fruit", "🍌", "Banana"),
    ("Pops when you heat the kernels", "🍿", "Popcorn"),
    ("Made from cocoa beans", "🍫", "Chocolate"),
    ("The orange vegetable rabbits love", "🥕", "Carrot"),
    ("Chips and fries are made from it", "🥔", "Potato"),
    ("Main ingredient in guacamole", "🥑", "Avocado"),
    ("Daily food for over half the world", "🍚", "Rice"),
    ("Made by bees, it almost never goes bad", "🍯", "Honey"),
    ("The fruit with its seeds on the outside", "🍓", "Strawberry"),
    ("A fruit that we use to make ketchup", "🍅", "Tomato"),
    ("Spicy for us, but birds can't feel the heat", "🌶", "Chilli"),
    ("Takes about two years to grow", "🍍", "Pineapple"),
])
FACT_SETS["facts_world"] = ("facts_world", "AROUND THE WORLD", "Which country is it?", "COUNTRY",
    "Twelve clues, twelve countries. Can you name them all before the flags are revealed?", [
    ("Home of the Eiffel Tower", "FR", "France"),
    ("Home of the Taj Mahal", "IN", "India"),
    ("Home of sushi", "JP", "Japan"),
    ("The country shaped like a boot", "IT", "Italy"),
    ("Land of the kangaroo", "AU", "Australia"),
    ("Home of the pyramids of Giza", "EG", "Egypt"),
    ("Famous for tulips and windmills", "NL", "Netherlands"),
    ("The biggest country in the world", "RU", "Russia"),
    ("Most of the Amazon rainforest is here", "BR", "Brazil"),
    ("Has a maple leaf on its flag", "CA", "Canada"),
    ("Home of Machu Picchu", "PE", "Peru"),
    ("The only home of the kiwi bird", "NZ", "New Zealand"),
])


# (name, title line 2, hook, colours, [(word, hint text, hint emoji or flag code or None)])
# The hint appears halfway through each countdown.
WORD_SETS = {
    "unscramble": ("unscramble", "THE WORDS!", "Unscramble the words! They get longer every round. Can you get all five?",
                   ((255, 140, 90), ((110, 30, 70), (30, 12, 40))),
                   [("PUZZLE", "you're watching one", None), ("RAINBOW", "seven colours", None), ("ELEPHANT", "an animal", None),
                    ("CHOCOLATE", "a sweet treat", None), ("BASKETBALL", "a sport", None)]),
    "words_animals": ("words_animals", "THE ANIMALS!", "Five scrambled animals. A picture clue appears halfway. Can you beat it before the clue?",
                      ((140, 230, 120), ((30, 90, 50), (10, 30, 24))),
                      [("ZEBRA", "it has stripes", "🦓"), ("RABBIT", "long ears", "🐰"), ("PENGUIN", "it loves the cold", "🐧"),
                       ("KANGAROO", "it jumps", "🦘"), ("CROCODILE", "big teeth", "🐊")]),
    "words_countries": ("words_countries", "THE COUNTRIES!", "Five scrambled countries. The flag appears halfway. Can you get it before the flag?",
                        ((120, 200, 255), ((30, 50, 120), (12, 14, 44))),
                        [("CHINA", "in Asia", "CN"), ("BRAZIL", "in South America", "BR"), ("GERMANY", "in Europe", "DE"),
                         ("THAILAND", "in Asia", "TH"), ("INDONESIA", "thousands of islands", "ID")]),
}



def value(metric, code):
    return COUNTRIES[code][1 if metric == "people" else 2]


def make_flags(rng, old):
    """old = the flag reels before this one."""
    n = len(old)
    if n < len(FLAG_SETS):
        title, hook, rows = FLAG_SETS[n]
    else:                            # every set shown once: mix them, keeping easy to impossible
        title, hook, _ = FLAG_SETS[0]
        recent = {r["flag"] for p in old[-8:] for r in p["rounds"]}      # no flag comes back within 8 reels
        rows = [rng.choice([x[2][k] for x in FLAG_SETS if x[2][k][0] not in recent]) for k in range(5)]
    order = ([0, 1, 2] * 2)[:5]
    while True:                      # right answers spread over A, B, C, never the same twice running
        rng.shuffle(order)
        if all(a != b for a, b in zip(order, order[1:])):
            break
    rounds = []
    for (code, right, *wrong), pos in zip(rows, order):
        opts = list(wrong)
        opts.insert(pos, right)
        rounds.append({"flag": code, "choices": opts, "answer": right})
    return {"kind": "quiz_flags", "title": title, "hook": hook, "rounds": rounds}


def make_higher(rng, n, used):
    """used = pairs already shown for this metric (as frozensets)."""
    if n < len(HIGHER_SETS):
        metric, pairs = HIGHER_SETS[n]
    else:
        metric, other = [("land", "people"), ("people", "land")][n % 2]
        pairs, seen = [], set()
        codes = sorted(COUNTRIES)
        for k in range(5):
            ok = []
            for a in codes:
                for b in codes:
                    if a >= b or {a, b} & seen or frozenset((a, b)) in used:
                        continue
                    big, small = sorted((a, b), key=lambda c: -value(metric, c))
                    ratio = value(metric, big) / value(metric, small)
                    trap = value(other, small) > 1.5 * value(other, big)   # feels like the other way round
                    if (k == 0 and 2 < ratio < 8 and not trap) or (k > 0 and trap and 1.25 < ratio < 3):
                        ok.append((a, b))
            pick = list(rng.choice(ok))
            rng.shuffle(pick)
            pairs.append(tuple(pick))
            seen |= set(pick)
    return {"kind": "quiz_higher", "metric": metric, "rounds": [list(p) for p in pairs]}


def make_missing(rng, n):
    theme = THEMES[n % 3]
    if n == 0:
        picked = MISSING_FIRST
    else:
        picked, gone_before = [], set()
        for size in (6, 9, 12):
            items = rng.sample(sorted(THINGS[theme]), size)
            gone = rng.choice([e for e in items if e not in gone_before])
            gone_before.add(gone)
            picked.append((items, gone))
    rounds = []
    for items, gone in picked:
        after = [e for e in items if e != gone]
        while any(a == b for a, b in zip(after, items)):
            rng.shuffle(after)
        rounds.append({"before": list(items), "after": after, "gone": gone, "name": THINGS[theme][gone]})
    return {"kind": "quiz_missing", "theme": theme, "rounds": rounds}


def make_other(rng, posts):
    """The 12:47 pm quiz: a fact table or unscramble set that hasn't run yet, every other day;
    in between, which country has more and what's missing take turns."""
    seen = lambda k: [p for p in posts if p["kind"] == k]
    used = {p["set"] for p in posts if "set" in p}
    facts = [("quiz_facts", s) for s in FACT_SETS if s not in used]
    words = [("quiz_words", s) for s in WORD_SETS if s not in used]
    last = max(posts, key=lambda p: (p["day"], p["slot"]))["day"] if posts else 0
    before = [p for p in posts if p["day"] == last and p["slot"] == 1]
    if (facts or words) and not (before and "set" in before[0]):
        table = facts and (not words or len(seen("quiz_facts")) <= len(seen("quiz_words")))
        kind, name = (facts if table else words)[0]
        return {"kind": kind, "set": name}
    old = seen("quiz_higher")
    if len(old) <= len(seen("quiz_missing")):
        return make_higher(rng, len(old), {frozenset(r) for p in old for r in p["rounds"]})
    return make_missing(rng, len(seen("quiz_missing")))


def check(p):
    k = p["kind"]
    if k == "quiz_flags":
        right = {c: r for _, _, rows in FLAG_SETS for c, r, *_ in rows}
        assert len(p["rounds"]) == 5 and len({r["flag"] for r in p["rounds"]}) == 5
        for r in p["rounds"]:
            assert len(set(r["choices"])) == 3 and r["answer"] in r["choices"] and right[r["flag"]] == r["answer"], r
    elif k == "quiz_higher":
        assert p["metric"] in ("people", "land") and len(p["rounds"]) == 5
        for a, b in p["rounds"]:
            x, y = value(p["metric"], a), value(p["metric"], b)
            assert max(x, y) / min(x, y) > 1.05, (a, b, x, y)
            assert amount(p["metric"], x) != amount(p["metric"], y), (a, b)
    elif k == "quiz_facts":
        rows = FACT_SETS[p["set"]][5]
        assert len(rows) == 12 and len({r[2] for r in rows}) == 12
    elif k == "quiz_words":
        words = WORD_SETS[p["set"]][4]
        assert len(words) == 5 and all(w.isalpha() and w.isupper() for w, _, _ in words)
        assert [len(w) for w, _, _ in words] == sorted(len(w) for w, _, _ in words)
    elif k == "quiz_missing":
        assert [len(r["before"]) for r in p["rounds"]] == [6, 9, 12]
        for r in p["rounds"]:
            assert len(set(r["before"])) == len(r["before"]) and THINGS[p["theme"]][r["gone"]] == r["name"]
            assert set(r["before"]) - set(r["after"]) == {r["gone"]} and len(r["after"]) == len(r["before"]) - 1


def amount(metric, n):
    if metric == "people":
        return f"{n / 1e9:.2f} billion" if n >= 1e9 else f"{n / 1e6:.{0 if n >= 2e7 else 1}f} million"
    return f"{n / 1e6:.{1 if n >= 1e7 else 2}f}M km²" if n >= 1e6 else f"{round(n, -3) / 1000:.0f},000 km²"


def flag_codes():
    return sorted(set(COUNTRIES) | {c for _, _, rows in FLAG_SETS for c, *_ in rows})
