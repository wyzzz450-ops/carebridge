#!/usr/bin/env python3
"""Draw the quote-and-policy use-case diagram (UML) and process diagram (BPMN-style) as SVG."""
from xml.sax.saxutils import escape

INK, LINE, FONT = "#14213D", "#34495E", "Helvetica,Arial,sans-serif"


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.o = w, h, []
        self.o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">')
        self.o.append(f'<rect width="{w}" height="{h}" fill="#fff"/>')
        self.o.append('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
                      f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker>'
                      '<marker id="o" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
                      f'<path d="M0,0 L10,5 L0,10" fill="none" stroke="{LINE}" stroke-width="1.4"/></marker></defs>')

    def text(self, x, y, s, size=12, weight="normal", anchor="middle", fill=INK, italic=False):
        st = ' font-style="italic"' if italic else ""
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{fill}"{st}>{escape(s)}</text>')

    def lines(self, x, y, rows, size=11.5, weight_first=False, fill=INK, gap=14):
        y0 = y - (len(rows) - 1) * gap / 2 + 4
        for i, r in enumerate(rows):
            self.text(x, y0 + i * gap, r, size, "bold" if (weight_first and i == 0) else "normal", fill=fill)

    def line(self, x1, y1, x2, y2, dash=False, arrow=None, width=1.3):
        d = ' stroke-dasharray="6,4"' if dash else ""
        m = f' marker-end="url(#{arrow})"' if arrow else ""
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="{width}"{d}{m}/>')

    def path(self, pts, arrow="a", dash=False):
        d = ' stroke-dasharray="6,4"' if dash else ""
        self.o.append(f'<polyline points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="{LINE}" stroke-width="1.3" marker-end="url(#{arrow})"{d}/>')

    def save(self, path):
        open(path, "w").write("\n".join(self.o + ["</svg>"]))


# =========================================================================== use cases
def use_case_diagram(path):
    s = Svg(1400, 860)
    s.text(700, 32, "Quote and enrol: UML use-case diagram", 18, "bold")

    def actor(x, y, label, system=False):
        if system:
            s.o.append(f'<rect x="{x-62}" y="{y-26}" width="124" height="52" rx="4" fill="#F2F2F2" stroke="{LINE}" stroke-width="1.2"/>')
            s.text(x, y - 8, "«system»", 10, italic=True)
            s.lines(x, y + 9, label.split("|"), 11.5, gap=13)
        else:
            s.o.append(f'<circle cx="{x}" cy="{y-34}" r="10" fill="#fff" stroke="{LINE}" stroke-width="1.4"/>')
            s.line(x, y - 24, x, y + 4); s.line(x - 16, y - 14, x + 16, y - 14)
            s.line(x, y + 4, x - 13, y + 24); s.line(x, y + 4, x + 13, y + 24)
            s.lines(x, y + 44, label.split("|"), 11.5, gap=13)

    # system boundary
    s.o.append(f'<rect x="300" y="60" width="800" height="780" rx="10" fill="#FAFBFD" stroke="{LINE}" stroke-width="1.4"/>')
    s.text(700, 86, "CareBridge: quote and enrolment", 14, "bold")

    uc = {}

    def usecase(key, x, y, label, w=230, h=58, fill="#EAF1FB"):
        s.o.append(f'<ellipse cx="{x}" cy="{y}" rx="{w/2}" ry="{h/2}" fill="{fill}" stroke="{LINE}" stroke-width="1.3"/>')
        s.lines(x, y, label.split("|"), 11.5, gap=14)
        uc[key] = (x, y, w / 2, h / 2)

    usecase("browse", 520, 140, "UC1 Browse plans|and benefits")
    usecase("request", 520, 260, "UC2 Request a quote")
    usecase("members", 880, 160, "UC3 Enter household|members", fill="#F3F6FA")
    usecase("area", 880, 250, "UC4 Verify address and|derive rating area", fill="#F3F6FA")
    usecase("price", 880, 345, "UC5 Price the quote|from the rate book", fill="#F3F6FA")
    usecase("accept", 520, 430, "UC6 Review and|accept the quote")
    usecase("decline", 880, 455, "UC7 Decline or let|the quote expire", fill="#F3F6FA")
    usecase("enrol", 520, 680, "UC8 Enrol and|issue the policy")
    usecase("identity", 880, 560, "UC9 Verify identity", fill="#F3F6FA")
    usecase("payment", 880, 660, "UC10 Set up premium|payment", fill="#F3F6FA")
    usecase("issue", 880, 770, "UC11 Create policy, parties,|benefits, first premium", fill="#F3F6FA")

    def edge_point(key, tx, ty):
        x, y, rx, ry = uc[key]
        dx, dy = tx - x, ty - y
        import math
        t = 1 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2) if (dx or dy) else 0
        return x + dx * t, y + dy * t

    def assoc(ax, ay, key):
        ex, ey = edge_point(key, ax, ay)
        s.line(ax, ay, ex, ey)

    def rel(frm, to, label):
        x1, y1 = uc[frm][:2]; x2, y2 = uc[to][:2]
        sx, sy = edge_point(frm, x2, y2); ex, ey = edge_point(to, x1, y1)
        s.line(sx, sy, ex, ey, dash=True, arrow="o")
        s.text((sx + ex) / 2 + 4, (sy + ey) / 2 - 5, label, 10, italic=True, fill="#4A5568")

    # actors
    actor(130, 190, "Prospective|customer")
    actor(130, 420, "Employer benefits|administrator")
    actor(130, 640, "Insurance agent")
    actor(1270, 300, "Rating engine", system=True)
    actor(1270, 520, "Identity|service", system=True)
    actor(1270, 650, "Payment|provider", system=True)
    actor(1270, 770, "Underwriter")

    for key in ("browse", "request", "accept"):
        assoc(160, 200, key)
    assoc(160, 430, "request"); assoc(160, 430, "accept")
    assoc(160, 650, "request"); assoc(160, 650, "enrol")
    assoc(1208, 300, "price")
    assoc(1208, 520, "identity")
    assoc(1208, 650, "payment")
    assoc(1240, 780, "identity")

    rel("request", "members", "«include»")
    rel("request", "area", "«include»")
    rel("request", "price", "«include»")
    rel("decline", "accept", "«extend»")
    rel("accept", "enrol", "«include»")
    rel("enrol", "identity", "«include»")
    rel("enrol", "payment", "«include»")
    rel("enrol", "issue", "«include»")
    s.save(path)


# =========================================================================== BPMN
def process_diagram(path):
    W, H = 1760, 1010
    s = Svg(W, H)
    s.text(W / 2, 30, "Quote to policy: process diagram (BPMN notation)", 18, "bold")
    lanes = [("Customer", "#FFFFFF"), ("CareBridge app", "#F7F9FC"), ("Rating & scheduling", "#FFFFFF"),
             ("Policy administration", "#F7F9FC"), ("Underwriting & services", "#FFFFFF")]
    top, lh, left = 50, 180, 20
    s.o.append(f'<rect x="{left}" y="{top}" width="{W-40}" height="{lh*len(lanes)}" fill="none" stroke="{LINE}" stroke-width="1.4"/>')
    for i, (name, fill) in enumerate(lanes):
        y = top + i * lh
        s.o.append(f'<rect x="{left}" y="{y}" width="{W-40}" height="{lh}" fill="{fill}" stroke="{LINE}" stroke-width="1"/>')
        s.o.append(f'<rect x="{left}" y="{y}" width="34" height="{lh}" fill="#E8EDF4" stroke="{LINE}" stroke-width="1"/>')
        s.o.append(f'<text x="{left+22}" y="{y+lh/2}" font-size="12.5" font-weight="bold" fill="{INK}" text-anchor="middle" transform="rotate(-90 {left+22} {y+lh/2})">{escape(name)}</text>')

    def cy(lane):
        return top + lane * lh + lh / 2 - 12

    def task(x, lane, rows, tables):
        y = cy(lane)
        s.o.append(f'<rect x="{x-78}" y="{y-30}" width="156" height="60" rx="9" fill="#EAF1FB" stroke="{LINE}" stroke-width="1.3"/>')
        s.lines(x, y, rows, 11.5, gap=14)
        s.text(x, y + 48, tables, 9.5, fill="#5B6B80", italic=True)
        return (x, y)

    def event(x, lane, kind, label=""):
        y = cy(lane)
        sw = {"start": 1.6, "end": 3.5, "timer": 1.6}[kind]
        s.o.append(f'<circle cx="{x}" cy="{y}" r="17" fill="#fff" stroke="{LINE}" stroke-width="{sw}"/>')
        if kind == "timer":
            s.o.append(f'<circle cx="{x}" cy="{y}" r="12" fill="none" stroke="{LINE}" stroke-width="1"/>')
            s.line(x, y, x, y - 8); s.line(x, y, x + 6, y)
        if label:
            s.lines(x, y + 34, label.split("|"), 10, gap=12)
        return (x, y)

    def gateway(x, lane, label):
        y = cy(lane)
        s.o.append(f'<polygon points="{x},{y-22} {x+22},{y} {x},{y+22} {x-22},{y}" fill="#FFF8E6" stroke="{LINE}" stroke-width="1.3"/>')
        s.text(x, y + 5, "X", 13, "bold")
        s.lines(x, y - 36, label.split("|"), 10.5, gap=12)
        return (x, y)

    def flow(pts, label=None, lx=None, ly=None):
        s.path(pts)
        if label:
            s.text(lx, ly, label, 10.5, "bold", fill="#2F3A4A")

    # Customer lane (0)
    st = event(90, 0, "start", "Customer|opens quote")
    t1 = task(220, 0, ["Enter household", "and plan choice"], "quote_member, quote_benefit")
    g1 = gateway(960, 0, "Accept?")
    t_dec = task(1110, 0, ["Decline quote"], "quote.status = DECLINED")
    e_dec = event(1270, 0, "end", "Quote|declined")
    t_pay = task(1290 - 10, 4, ["Authorize", "payment method"], "policy_premium (first)")
    # App lane (1)
    t2 = task(400, 1, ["Verify address,", "derive rating area"], "postal_address, county_rating_area")
    t4 = task(780, 1, ["Present quote,", "start 30-day clock"], "quote.status = PRESENTED")
    tm = event(780, 2, "timer", "30 days|no answer")
    t_exp = task(960, 2, ["Expire quote"], "quote.status = EXPIRED")
    e_exp = event(1110, 2, "end", "Quote|expired")
    t_docs = task(1620, 1, ["Send policy", "documents"], "lake.document")
    e_ok = event(1620, 0, "end", "Policy|issued")
    # Rating lane (2)
    t3 = task(590, 2, ["Price quote from", "rate book"], "plan_rate -> quote.monthly_premium")
    # Policy admin lane (3)
    t5 = task(960, 3, ["Verify identity"], "quote_event IDENTITY_VERIFIED")
    g2 = gateway(1120, 3, "Verified?")
    t_rev = task(1120, 4, ["Manual review", "(underwriter)"], "quote_event")
    t6 = task(1450, 3, ["Issue policy"], "insurance_policy, policy_party, policy_benefit")
    # External lane (4): identity service + payment drawn as tasks above (t_pay)

    # flows
    flow([(st[0] + 17, st[1]), (t1[0] - 78, t1[1])])
    flow([(t1[0], t1[1] + 30), (t1[0], cy(1)), (t2[0] - 78, t2[1])])
    flow([(t2[0], t2[1] + 30), (t2[0], cy(2)), (t3[0] - 78, t3[1])])
    flow([(t3[0], t3[1] - 30), (t3[0], cy(1)), (t4[0] - 78, t4[1])])
    flow([(t4[0] + 78, t4[1]), (g1[0], t4[1]), (g1[0], g1[1] + 22)])
    flow([(g1[0] + 22, g1[1]), (t_dec[0] - 78, t_dec[1])], "No", g1[0] + 36, g1[1] - 6)
    flow([(t_dec[0] + 78, t_dec[1]), (e_dec[0] - 17, e_dec[1])])
    # timer boundary on present quote -> expire
    flow([(tm[0] + 17, tm[1]), (t_exp[0] - 78, t_exp[1])])
    flow([(t4[0], t4[1] + 30), (tm[0], tm[1] - 17)])
    flow([(t_exp[0] + 78, t_exp[1]), (e_exp[0] - 17, e_exp[1])])
    # yes -> verify identity
    flow([(g1[0] - 22, g1[1]), (880, g1[1]), (880, cy(3)), (t5[0] - 78, t5[1])], "Yes", 866, g1[1] - 6)
    flow([(t5[0] + 78, t5[1]), (g2[0] - 22, g2[1])])
    flow([(g2[0], g2[1] + 22), (t_rev[0], t_rev[1] - 30)], "No", g2[0] + 14, g2[1] + 40)
    flow([(t_rev[0] + 78, t_rev[1]), (t_pay[0] - 78, t_pay[1])])
    flow([(g2[0] + 22, g2[1]), (1240, g2[1]), (1240, cy(4) - 50), (t_pay[0] - 30, cy(4) - 50), (t_pay[0] - 30, t_pay[1] - 30)], "Yes", 1180, g2[1] - 6)
    flow([(t_pay[0] + 78, t_pay[1]), (t6[0], t_pay[1]), (t6[0], t6[1] + 30)])
    flow([(t6[0] + 78, t6[1]), (t_docs[0], t6[1]), (t_docs[0], t_docs[1] + 30)])
    flow([(t_docs[0], t_docs[1] - 30), (e_ok[0], e_ok[1] + 17)])

    # legend + note
    ly = top + lh * len(lanes) + 24
    s.text(left, ly, "Every task also appends a row to ods.quote_event (the workflow log, partitioned by month). "
           "Tables in italics are written by that task.", 12, anchor="start", fill="#2F3A4A")
    s.text(left, ly + 20, "Rating uses only age, tobacco use, rating area and family size; no health information is collected in this process.",
           12, anchor="start", fill="#2F3A4A")
    s.save(path)


if __name__ == "__main__":
    use_case_diagram("fig_use_cases.svg")
    process_diagram("fig_quote_process.svg")
