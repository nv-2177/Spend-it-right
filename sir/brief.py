"""Reading briefs and change requests. Rules always work; Gemini, if configured, fills what rules miss."""
import re
from . import llm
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
}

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

def parse(text):
    low = text.lower()
    product = next((p for p in PRODUCTS if re.search(rf"\b{p}s?\b", low)), None)
    age = re.search(r"(\d{2})\s*(?:-|–|to)\s*(\d{2})", low)
    eng, reach = "engagement" in low, any(w in low for w in ("reach", "awareness", "views"))
    out = {"product": product, "budget": money(text), "audience_age": [int(age[1]), int(age[2])] if age else None,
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

def revise(text, constraints, ids_by_alias):
    """Return (new constraints, list of understood changes). Unknown requests change nothing."""
    c, low, done = {**constraints}, text.lower(), []
    if re.search(r"budget|spend|reduce|increase|raise|cut", low) and money(text):
        c["budget"] = money(text); done.append(f"Budget set to {rupees(c['budget'])}")
    for alias, cid in aliases_in(text, ids_by_alias):
        if re.search(r"remove|exclude|drop|without", low):
            c["excluded"] = sorted(set(c.get("excluded", [])) | {cid})
            c["pinned"] = [p for p in c.get("pinned", []) if p != cid]
            done.append(f"Removed {alias}")
        elif re.search(r"keep|include|add|pin", low):
            c["pinned"] = sorted(set(c.get("pinned", [])) | {cid})
            c["excluded"] = [p for p in c.get("excluded", []) if p != cid]
            done.append(f"Kept {alias} in the plan")
    if re.search(r"(?:priorit\w+|more|focus on) engagement", low):
        c["engagement"] = 0.8; done.append("Engagement weighted at 80%")
    elif re.search(r"(?:priorit\w+|more|focus on) (?:reach|views|awareness)", low):
        c["engagement"] = 0.2; done.append("Reach weighted at 80%")
    if "emerging" in low:
        c["emerging"] = True; done.append("Emerging creators boosted by 25%")
    if "risk" in low:
        if re.search(r"allow|accept|include", low):
            c["avoid_high"] = False; done.append("High-risk creators allowed, at half value")
        elif re.search(r"avoid|\bno\b|exclude|remove", low):
            c["avoid_high"] = True; done.append("High-risk creators excluded")
    if m := re.search(r"(?:at most|max(?:imum)?(?: of)?|only|up to)\s*(\d{1,2})\s*creators", low):
        c["max_creators"] = max(1, int(m[1])); done.append(f"At most {c['max_creators']} creators")
    if m := re.search(r"(?:reserve\D{0,10}(\d{1,2})\s*%|(\d{1,2})\s*%\s*reserve)", low):
        c["reserve"] = int(m[1] or m[2]) / 100; done.append(f"Reserve set to {c['reserve']:.0%}")
    return c, done
