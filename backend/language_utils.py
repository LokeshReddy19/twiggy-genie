"""Normalize only the copy used for constraint extraction."""
import re

ALLERGEN_ALIASES = {
    "moongfali": "peanut", "mungfali": "peanut", "मूंगफली": "peanut",
    "मूँगफली": "peanut", "groundnuts": "peanut", "groundnut": "peanut",
    "doodh": "dairy", "दूध": "dairy", "anda": "egg", "अंडा": "egg",
    "jhinga": "shellfish", "झींगा": "shellfish", "gehun": "gluten",
    "गेहूं": "gluten", "गेहूँ": "gluten", "soya": "soy", "सोया": "soy",
    "tree_nut": "tree nuts", "tree nut": "tree nuts",
}
ALLERGEN = r"(?:peanuts?|dairy|milk|eggs?|shellfish|gluten|soy|tree nuts)"
ALLERGY = r"(?:allerg(?:y|ies|ic)|एलर्जी)"
ALIASES = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, ALLERGEN_ALIASES)) + r")(?!\w)")


def normalize_hinglish_constraints(message):
    text = message.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    text = ALIASES.sub(lambda match: ALLERGEN_ALIASES[match[1]], text)
    text = re.sub(r"(\d+)\s*(?:minutes?|mins?|मिनट)\s*(?:mein|me|में|ke andar|के अंदर)(?!\w)",
                  r"within \1 minutes", text)
    text = re.sub(r"(?:₹\s*)?(\d[\d,]*)\s*(?:rupees?|rs\.?|rupaye|rupay|रुपये|रुपए|₹)?\s*"
                  r"(?:ke andar|के अंदर|se kam|से कम)(?!\w)", r"under \1", text)
    text = re.sub(r"(?<!\w)(?:sirf veg|सिर्फ वेज|शाकाहारी|वेज)(?!\w)", "vegetarian", text)
    text = re.sub(r"(?<!\w)जैन(?!\w)", "jain", text)
    text = re.sub(r"(?<!\w)(?:teekha|tikha|तीखा)(?!\w)", "spicy", text)
    group = rf"{ALLERGEN}(?:\s*(?:,|and|aur|और)\s*{ALLERGEN})*"

    def exclusions(match):
        return " ".join("no " + a for a in re.findall(ALLERGEN, match[1]))

    text = re.sub(rf"(?<!\w)({group})\s+(?:nahi[n]?|नहीं|mat dalo|मत डालो|"
                  rf"(?:(?:se|से)\s+)?{ALLERGY}(?:\s+(?:hai|है))?)(?!\w)", exclusions, text)
    return re.sub(rf"(?<!\w)(?:no|without|avoid|bina|बिना|{ALLERGY}\s+(?:to|from))\s+"
                  rf"({group})(?!\w)", exclusions, text)


def requires_allergy_clarification(message):
    if not re.search(r"allerg|एलर्जी", message, re.I):
        return False
    normalized = normalize_hinglish_constraints(message)
    return bool(re.search(r"allerg|एलर्जी", normalized)) or not re.search(
        rf"\bno {ALLERGEN}\b", normalized)


def is_hinglish(message):
    return bool(re.search(r"[\u0900-\u097f]|\b(?:mujhe|chahiye|nahi|haan|hai|karo|andar|mein|sirf)\b",
                          message, re.I))
