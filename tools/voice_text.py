"""What an answer clip should say, shared by tools/fix_voice.py and tools/check_voice.py."""
import difflib, re, unicodedata

OR = {"hi": " या ", "mr": " किंवा ", "en": " or "}


def speakable(text, lang):
    """What the card shows is not always what should be read out: drop rule numbers, read brackets and slashes as words."""
    text = re.sub(r"\s*\((?:नियम|rule)\s+\d+(?:\(\w+\))*\)", "", text)    # "(नियम 5(1)(e))", "(rule 5(1)(e))"
    text = re.sub(r"\s*\(([^()]+)\)", r", \1,", text)                    # "डिब्बा (टेट्रा पैक)." -> "डिब्बा, टेट्रा पैक."
    text = re.sub(r"\s+/\s+", OR[lang], text)                             # "सैशे / पाउच" -> "सैशे या पाउच"
    return re.sub(r",\s*([.।,;])", r"\1", text)


def sentences(text):
    return [p.strip() for p in re.split(r"(?<=[.।?!])\s+", text) if p.strip()]


def chunks(text, min_words=4):
    """Sentences to render one request at a time. A sentence of a word or two ("Thermocol.") comes out
    faint and mumbled on its own, so short ones are joined to the next: "Thermocol. Blue bin, Dry waste."."""
    out = []
    for s in sentences(text):
        if out and len(out[-1].split()) < min_words:
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def norm(s):
    """Compare sounds, not spelling: drop punctuation, nukta and the vowel-length and nasal marks Whisper varies on."""
    s = unicodedata.normalize("NFD", s.lower())
    s = re.sub(r"[\u093c\u0901\u0902\u0903\u094d]", "", s)      # nukta, chandrabindu, anusvara, visarga, virama
    s = s.translate(str.maketrans("\u0940\u0942\u0947\u0948\u094b\u094c", "\u093f\u0941\u0947\u0947\u094b\u094b"))  # long vowel signs -> short
    s = re.sub(r"[\s.,;:!?\u0964\u0965'\"\u201c\u201d\u2018\u2019()\[\]\-\u2013\u2014\u2026/]", "", s)  # punctuation and spaces
    return s


def similarity(text, heard):
    return difflib.SequenceMatcher(None, norm(text), norm(heard), autojunk=False).ratio()
