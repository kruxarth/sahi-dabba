"""What an answer clip should say, shared by tools/fix_voice.py and tools/check_voice.py."""
import re

OR = {"hi": " या ", "mr": " किंवा ", "en": " or "}


def speakable(text, lang):
    """What the card shows is not always what should be read out: drop rule numbers, read brackets and slashes as words."""
    text = re.sub(r"\s*\((?:नियम|rule)\s+\d+(?:\(\w+\))*\)", "", text)    # "(नियम 5(1)(e))", "(rule 5(1)(e))"
    text = re.sub(r"\s*\(([^()]+)\)", r", \1,", text)                    # "डिब्बा (टेट्रा पैक)." -> "डिब्बा, टेट्रा पैक."
    text = re.sub(r"\s+/\s+", OR[lang], text)                             # "सैशे / पाउच" -> "सैशे या पाउच"
    return re.sub(r",\s*([.।,;])", r"\1", text)


def sentences(text):
    return [p.strip() for p in re.split(r"(?<=[.।?!])\s+", text) if p.strip()]
