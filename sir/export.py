"""CSV and PDF copies of a saved plan. Only values already stored in the plan."""
import csv, io
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from .optimiser import rupees

def to_csv(row):
    p = row["body"]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["creator", "category", "followers", "posts", "price_per_post_inr", "budget_inr", "views_low", "views_expected",
                "views_high", "likes_low", "likes_expected", "likes_high", "comments_low", "comments_expected",
                "comments_high", "risk", "data", "price_basis", "audience", "version", "status"])
    for r in p["rows"]:
        w.writerow([r["alias"], r["category"], r["followers"], r["posts"], r["price"], r["spend"], *r["views"], *r["likes"],
                    *r["comments"], r["risk"], "simulated", "simulated", "unknown", row["id"], "approved" if row["approved"] else "draft"])
    return out.getvalue().encode("utf-8-sig")

def to_pdf(row):
    p, q = row["body"], row["body"]["requirements"]
    styles = getSampleStyleSheet()
    # The built-in PDF fonts have no rupee sign.
    def text(s, style="BodyText"):
        return Paragraph(escape(str(s).replace("₹", "Rs ").replace("\u2212", "-")), styles[style])
    def rng(x):
        return f"{x[1]:,} ({x[0]:,} to {x[2]:,})"
    def table(data):
        t = Table([[text(c) for c in line] for line in data], repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#8A8696")),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCD6F7")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t
    flow = [text(f"Campaign plan, version {row['id']} ({'APPROVED' if row['approved'] else 'draft'})", "Title"),
            text("Simulated data", "Heading3"),
            text(f"Product: {row['product']}. Budget: {rupees(p['budget'])}. Spend: {rupees(p['spend'])}. Reserve: {rupees(p['reserve'])}. "
                 f"Engagement weight: {q['engagement']:.0%}."),
            text("All creators, posts and prices are simulated. Audience age and location are unknown."),
            table([["Campaign total", "Expected (low to high)"]] + [[k.title(), rng(p["totals"][k])] for k in ("views", "likes", "comments")]),
            Spacer(1, 12),
            table([["Creator", "Posts", "Budget", "Views per post", "Risk"]] +
                  [[r["alias"], r["posts"], rupees(r['spend']), rng(r["views"]), r["risk"]] for r in p["rows"]])]
    for r in p["rows"]:
        flow += [text(r["alias"], "Heading3")] + [text("- " + w) for w in r["why"] + r["flags"]]
        flow += [text("Could be wrong if: " + "; ".join(r["wrong"]) + ".")]
    flow += [text("Left out", "Heading2")] + [text(f"{s['alias']}: {s['why']}") for s in p["sacrificed"]]
    flow += [text("Limits", "Heading2"), text(f"Data: {p['source']['name']}, posts up to {p['data_end']}. "
                                              "Risk flags are reasons to review, not proof of fraud.")]
    out = io.BytesIO()
    def stamp(canvas, doc):  # every page, not only the first
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(A4[0] - 72, A4[1] - 40, "Simulated data")
    SimpleDocTemplate(out, pagesize=A4, title=f"Campaign plan {row['id']}").build(flow, onFirstPage=stamp, onLaterPages=stamp)
    return out.getvalue()
