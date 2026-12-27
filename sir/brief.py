"""Reading briefs and change requests. Rules always work; Gemini, if configured, fills what rules miss."""
import re
from . import llm
from .data import CATS
from .optimiser import rupees

# product: (creator categories to search, words used for brand fit)
PRODUCTS = {
    "sunscreen": (["beauty", "fitness", "travel", "fashion"], "sunscreen spf skincare skin summer outdoor beach sun routine"),
    "skincare": (["beauty", "fashion"], "skincare skin serum moisturizer routine acne glow"),
    "makeup": (["beauty", "fashion"], "makeup cosmetics lipstick foundation tutorial"),
    "shoe": (["fashion", "fitness", "travel"], "shoes sneakers running outfit streetwear"),
    "clothing": (["fashion", "beauty"], "fashion outfit clothing haul lookbook style"),
    "snack": (["food", "fitness", "gaming"], "snack food taste recipe college"),
    "protein": (["fitness", "food"], "protein workout gym nutrition fitness"),
    "phone": (["tech", "gaming"], "smartphone phone camera unboxing review android iphone"),
    "laptop": (["tech", "gaming", "education"], "laptop computer study review performance"),
    "app": (["tech", "education"], "app mobile study productivity review"),
    "luggage": (["travel"], "travel backpack luggage trip packing"),
    "headphones": (["tech", "gaming", "fitness"], "headphones audio review unboxing gadget workout stream"),
    "coffee": (["food", "education", "travel"], "coffee cafe taste breakfast study college"),
    "drink": (["food", "fitness", "travel"], "drink taste summer workout snack outdoor"),
}
# Other words a manager may use for the same products, including a few in Hindi.
ALIASES = {
    "sunscreen": r"sun ?cream|sun ?block|sun ?screen|spf (?:lotion|gel|cream)|सनस्क्रीन",
    "skincare": r"skin care|serums?|moisturi[sz]ers?|face ?wash(?:es)?|स्किनकेयर",
    "makeup": r"make-up|cosmetics?|lipsticks?|foundations?|मेकअप",
    "shoe": r"sneakers?|footwear|जूते",
    "clothing": r"apparel|clothes|t-?shirts?|fashion (?:line|brand|label)|कपड़े",
    "snack": r"chips|biscuits?|cookies?|namkeen|स्नैक",
    "protein": r"whey|protein (?:bar|powder)s?|प्रोटीन",
    "phone": r"smart ?phones?|mobile phones?|handsets?|फ़ोन|फोन",
    "laptop": r"notebook computers?|लैपटॉप",
    "app": r"applications?|ऐप",
    "luggage": r"backpacks?|suitcases?|travel bags?",
    "headphones": r"ear ?phones?|ear ?buds|headsets?",
    "drink": r"beverages?|juices?|energy drinks?|soft drinks?",
    "coffee": r"कॉफ़ी|कॉफी",
}
AUDIENCE = (r"college students|school students|students|teenagers|teens|young adults|young audiences|young people|working professionals|"
            r"professionals|parents|gamers|women|men")

def money_match(text):
    """(amount, start, end) of the budget in the text, or None.

    Currency marks and lakh/crore win over a number that merely follows "budget"."""
    num, unit = r"(\d[\d,]*(?:\.\d+)?)", r"(lakhs?|lacs?|crores?|cr|k)"
    patterns = [(rf"(?:₹|\brs\.?|\binr\b)\s*{num}(?:\s*{unit}\b)?", 0),
                (rf"{num}\s*(lakhs?|lacs?|crores?)\b", 0),
                (rf"budget\D{{0,20}}?{num}(?:\s*{unit}\b)?", 1000)]  # so "budget phone for ages 18-24" is not ₹18
    for pattern, floor in patterns:
        for m in re.finditer(pattern, text, re.I):
            u = (m.group(2) or "").lower()
            mult = 1e5 if u.startswith(("lakh", "lac")) else 1e7 if u.startswith("cr") else 1e3 if u == "k" else 1
            value = int(round(float(m.group(1).replace(",", "")) * mult))
            if value > 0 and value >= floor:
                # For "budget ... 500000" only the amount is replaced, not the words before it.
                start = m.start(1) if floor else m.start()
                return value, start, m.end()
    return None

def money(text):
    found = money_match(text)
    return found[0] if found else None

def with_budget(text, value):
    """The same brief with its budget changed. A brief without a budget is returned as it is."""
    found = money_match(text)
    if not found or found[0] == value:
        return text
    number = text[found[1]:found[2]]
    tail = number[len(number.rstrip(" ,.")):]  # keep punctuation that followed the number
    return text[:found[1]] + rupees(value) + tail + text[found[2]:]

def find_product(low):
    """The product named first in the text, by its own name or another word for it."""
    found = []
    for p in PRODUCTS:
        rx = rf"\b{p}s?\b" + (f"|{ALIASES[p]}" if p in ALIASES else "")
        if m := re.search(rx, low):
            found.append((m.start(), p))
    return min(found)[1] if found else None

def words_for(text):
    """Words of a brief used to match creators when the product has no preset."""
    skip = set("we are is the a an and or our for to of in on with budget lakh lakhs crore campaign launching launch new "
               "want product brand reach awareness engagement total rs inr creators prioritize prioritise authentic".split())
    return " ".join(w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in skip)[:400]

def parse(text):
    low = text.lower()
    product = find_product(low)
    age = re.search(r"(\d{2})\s*(?:-|–|to)\s*(\d{2})", low)
    eng, reach = "engagement" in low, any(w in low for w in ("reach", "awareness", "views"))
    out = {"product": product, "budget": money(text), "audience_age": [int(age[1]), int(age[2])] if age else None,
           "audience": sorted(set(re.findall(rf"\b(?:{AUDIENCE})\b", low))),
           "objectives": [n for n, hit in (("awareness", "awareness" in low), ("reach", "reach" in low), ("engagement", eng)) if hit],
           "engagement": 0.8 if eng and not reach else 0.2 if reach and not eng else 0.5,
           "authenticity_first": bool(re.search(r"authentic|genuine|trust", low)), "read_by": "rules"}
    if not (out["product"] and out["budget"]):
        got = llm.ask_json("Read this marketing brief. Reply as JSON {\"product\": one of " + str(list(PRODUCTS)) +
                           " or null, \"budget_inr\": integer or null}. Brief: " + text[:2000])
        if isinstance(got, dict):
            if not out["product"] and got.get("product") in PRODUCTS:
                out["product"], out["read_by"] = got["product"], "rules and Gemini"
            if not out["budget"] and isinstance(got.get("budget_inr"), int) and got["budget_inr"] > 0:
                out["budget"], out["read_by"] = got["budget_inr"], "rules and Gemini"
    out["categories"] = PRODUCTS[out["product"]][0] if out["product"] else None
    out["missing"] = [k for k in ("product", "budget") if not out[k]]
    return out

def aliases_in(text, ids_by_alias):
    """Creator numbers mentioned in free text, as (alias, id)."""
    found = []
    for num in re.findall(r"(?:creator\s*#?|#)(\d+)", text.lower()):
        alias = f"Creator {int(num):04d}"
        if alias in ids_by_alias:
            found.append((alias, ids_by_alias[alias]))
    return found

def change_budget(low, text, current):
    """The new budget a change request asks for, or None. "by ₹2 lakh" and "by 20%" are relative."""
    if not re.search(r"budget|spend|reduce|increase|raise|cut|lower", low):
        return None
    down = bool(re.search(r"reduce|cut|lower|decrease", low))
    if pct := re.search(r"\bby\s+(\d{1,3})\s*(?:%|percent)", low):
        return max(1, round(current * (1 - int(pct[1]) / 100 if down else 1 + int(pct[1]) / 100)))
    found = money_match(text)
    if not found:
        return None
    if re.search(r"\bby\s*$", low[:found[1]]):
        return max(1, current - found[0] if down else current + found[0])
    return found[0]

def revise(text, constraints, ids_by_alias):
    """Return (new constraints, list of understood changes). Unknown requests change nothing."""
    c, low, done = {**constraints}, text.lower(), []
    current = c.get("budget", 0)
    if (budget := change_budget(low, text, current)) is not None:
        c["budget"] = budget; done.append(f"Budget set to {rupees(budget)}")
    for alias, cid in aliases_in(text, ids_by_alias):
        if re.search(r"remove|exclude|drop|without", low):
            c["excluded"] = sorted(set(c.get("excluded", [])) | {cid})
            c["pinned"] = [p for p in c.get("pinned", []) if p != cid]
            done.append(f"Removed {alias}")
        elif re.search(r"keep|include|add|pin", low):
            c["pinned"] = sorted(set(c.get("pinned", [])) | {cid})
            c["excluded"] = [p for p in c.get("excluded", []) if p != cid]
            done.append(f"Kept {alias} in the plan")
    # A goal: "prioritise engagement", "change the objective to brand awareness", "engagement instead of reach".
    ask = r"(?:priorit\w+|more|focus(?:ing)? on|objective (?:is|to)|goal (?:is|to)|switch to|change to)\s+(?:brand )?"
    if re.search(r"balanced?\b", low) and re.search(r"goal|objective|reach|engagement", low):
        c["engagement"] = 0.5; done.append("Reach and engagement weighted equally")
    elif re.search(ask + "engagement", low) or "engagement instead" in low:
        c["engagement"] = 0.8; done.append("Engagement weighted at 80%")
    elif re.search(ask + r"(?:reach|views|awareness)", low) or re.search(r"(?:reach|awareness|views) instead", low):
        c["engagement"] = 0.2; done.append("Reach weighted at 80%")
    off = r"(?:\bno\b|don'?t|do not|stop|without|remove|less)[^.]{0,30}"
    if "emerging" in low:
        c["emerging"] = not re.search(off + "emerging", low)
        done.append("Emerging creators boosted by 25%" if c["emerging"] else "Emerging boost off")
    if re.search(r"authentic|genuine|trustworthy", low) and not aliases_in(text, ids_by_alias):
        c["authentic_first"] = True; done.append("Authentic creators first: medium and uncertain risk count for less")
    if "risk" in low:
        if re.search(r"low[- ]risk only|only low[- ]risk", low):
            c["low_risk_only"] = True; done.append("Low-risk creators only")
        elif re.search(r"allow|accept|include", low):
            c["avoid_high"] = False; done.append("High-risk creators allowed, at half value")
        elif re.search(r"avoid|\bno\b|exclude|remove", low):
            c["avoid_high"] = True; done.append("High-risk creators excluded")
    if m := re.search(r"(?:at most|max(?:imum)?(?: of)?|only|up to|limit(?: to)?)\s*(\d{1,2})\s*creators", low):
        c["max_creators"] = max(1, min(30, int(m[1]))); done.append(f"At most {c['max_creators']} creators")
    if m := re.search(r"(?:reserve\D{0,10}(\d{1,2})\s*%|(\d{1,2})\s*%\s*reserve)", low):
        c["reserve"] = min(50, int(m[1] or m[2])) / 100; done.append(f"Reserve set to {c['reserve']:.0%}")
    return c, done
