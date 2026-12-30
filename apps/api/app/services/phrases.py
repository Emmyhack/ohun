"""Consent phrases (section 9): 8 to 12 common words, random, expire after 120 seconds, work once."""

import secrets

# Short, common, easy to say and to recognise. No names, numbers or words that sound alike.
WORDS = """
apple garden river window yellow bread market morning orange table chair music water simple happy
basket pencil sister brother family yesterday tomorrow evening kitchen bottle bucket ladder mango
village city road bridge school teacher doctor farmer driver kettle blanket pillow candle mirror
button pocket jacket shirt shoe hat bicycle motor engine wheel paper letter story picture camera
summer winter cloud thunder lightning forest flower tomato pepper onion rice beans yam plantain
chicken goat horse donkey camel tiger lion monkey parrot eagle turtle rabbit butterfly
quiet gentle strong bright little heavy early later always never often together slowly quickly
""".split()

PHRASE_SECONDS = 120


def new_phrase() -> str:
    n = 8 + secrets.randbelow(5)  # 8 to 12 words
    chosen: list[str] = []
    while len(chosen) < n:
        w = secrets.choice(WORDS)
        if w not in chosen:
            chosen.append(w)
    return " ".join(chosen)
