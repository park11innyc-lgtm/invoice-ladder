"""Money checks, from four invoices to a whole company's books. One rule family; every level adds rules, records or both."""
import itertools, random
from util import day, mail, plus

TITLE = "Check the invoices"
TODAY = "2027-04-01"
# level: (deals, deals per customer, what is switched on)
BASE = {"wrong"}
L3 = BASE | {"missing", "void", "dup"}
L4 = L3 | {"parts", "credit"}
L5 = L4 | {"pay", "messages"}
L6 = L5 | {"silent", "replaced"}
L7 = L6 | {"combo"}
LEVELS = {1: (4, 1, BASE), 2: (12, 1, BASE | {"missing"}), 3: (30, 1.5, L3), 4: (30, 1.5, L4), 5: (40, 1.5, L5), 6: (80, 2, L6), 7: (80, 3, L7), 8: (200, 3, L7), 9: (500, 3, L7)}


def setup(level):
    """Above level 9 the books keep doubling, so there is always a harder level."""
    return LEVELS[level] if level in LEVELS else (500 * 2 ** (level - 9), 3, L7)


def policy(level):
    on = setup(level)[2]
    has = lambda *x: all(k in on for k in x)
    rules = []
    if has("parts"):
        rules.append("A deal is billed in monthly installments. Installment 1 is due to be invoiced on start_date, installment 2 one month later on the same day of the month, and so on. Every installment except the last is amount_cents divided by installments, rounded down. The last one is the rest.")
    else:
        rules.append("Each deal should have one invoice, for the deal's amount_cents.")
    if has("messages"):
        rules.append("messages.txt can change a deal. Follow messages from Finance only. If Finance gives a new amount per installment from some installment on, use it for that installment and all later ones, including the last. If Finance stops a deal after some installment, later ones are not due."
                     + (" If Finance writes about the same deal more than once, only its latest message about that deal counts." if has("replaced") else ""))
    if has("void"):
        rules.append("Ignore invoices with status = void" + (", and the credit notes on them." if has("credit") else "."))
    if has("dup"):
        rules.append(f"If two invoices are for the same deal{' and installment' if has('parts') else ''}, the one with the higher invoice_id is a duplicate.")
    if has("credit"):
        rules.append("An invoice's net amount is its amount minus its credit notes. A duplicate's net amount counts as 0.")
    if has("pay"):
        rules.append("A payment that names invoices in its reference goes to those invoices in the order named: each one takes up to what is still open on it, and whatever is left over goes to the last one named. Apply payments in order of payment_id.")
    if has("silent"):
        rules.append("A payment that names no invoice goes to the invoice of the same customer whose net amount equals the payment, if exactly one invoice that is not void and not a duplicate fits. "
                     + ("If none fits, look for sets of two or three such invoices of that customer whose net amounts add up to the payment. If exactly one set fits, the payment pays each invoice in it in full. " if has("combo") else "")
                     + "Otherwise the payment is unmatched. Decide this from net amounts alone, whatever else has been paid.")
    net = "net amount" if has("credit") else "amount"
    what = []
    if has("missing"):
        what.append('missing: an installment due to be invoiced on or before today that has no invoice. record: "<deal_id>-<installment>". cents: the amount that should have been billed.' if has("parts") else "missing: a deal with no invoice. record: the deal_id. cents: the deal's amount.")
    if has("dup"):
        what.append("duplicate: record: the invoice_id. cents: 0.")
    what.append(f"wrong_amount: an invoice{' that is not a duplicate' if has('dup') else ''} whose {net} is not what should have been billed. record: the invoice_id. cents: {net} minus the right amount.")
    if has("pay"):
        what += ["unpaid: an invoice that is not a duplicate, issued 30 or more days before today, that has been paid less than its net amount. record: the invoice_id. cents: what is still owed.",
                 "overpaid: an invoice, duplicates included, that has been paid more than its net amount. record: the invoice_id. cents: the excess."]
    if has("silent"):
        what.append("unmatched: record: the payment_id. cents: the payment's amount.")
    return (f"Today is {TODAY}. " if has("parts") else "") + "All amounts are in cents.\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(rules, 1)) + "\nReport every one of these:\n" + "\n".join("- " + x for x in what)


def answer_format(level):
    on = setup(level)[2]
    kinds = [k for k, need in (("missing", "missing"), ("duplicate", "dup"), ("wrong_amount", "wrong"), ("unpaid", "pay"), ("overpaid", "pay"), ("unmatched", "silent")) if need in on]
    return '{"findings": [{"type": "<' + " or ".join(kinds) + '>", "record": "<see above>", "cents": <integer>}, ...]}'


def due(start, k):
    y, m, d = map(int, start.split("-"))
    m += k - 1
    return f"{y + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}-{d:02d}"


def split(amount, n):
    return {k: amount // n if k < n else amount - amount // n * (n - 1) for k in range(1, n + 1)}


def generate(level, seed):
    r = random.Random(f"ladder-money-{level}-{seed}")
    size, per, on = setup(level)
    has = lambda *x: all(k in on for k in x)
    customers = [f"Customer {i:03d}" for i in range(1, max(1, round(size / per)) + 1)]
    kinds = [k for k, need in (("wrong", "wrong"), ("missing", "missing"), ("void", "void"), ("dup", "dup"), ("credit_ok", "credit"), ("credit_wrong", "credit"), ("raise", "messages"), ("stop", "messages"), ("asked", "messages"),
                               ("unpaid", "pay"), ("part", "pay"), ("over", "pay"), ("dup_paid", "pay"), ("lump", "pay"), ("lump_short", "pay"), ("day30", "pay"), ("day29", "pay"), ("silent_one", "silent"), ("silent_two", "silent"),
                               ("raise_twice", "replaced"), ("stop_undone", "replaced")) if need in on]
    # every kind at least once; about 40% of the books have something to notice
    times = max(1, int(size * .4 / len(kinds)))
    spec = kinds * times if level > 1 else ["wrong"]
    spec += ["plain"] * (size - len(spec))
    r.shuffle(spec)
    deals, bills, notes, pays, says = [], [], [], [], []
    facts = dict(change={}, stop={}, asked={}, first_change={}, first_stop={})

    def bill(d, k, amount, issued, status="sent"):
        bills.append(dict(invoice_id="", deal_id=d["deal_id"], customer=d["customer"], installment=k, issue_date=issued, amount_cents=amount, status=status, _kind="", _open=True))
        return bills[-1]

    def pay(ones, amount=None, named=True):
        ones = [ones] if isinstance(ones, dict) else ones
        pays.append(dict(payment_id="", date=min(TODAY, plus(max(b["issue_date"] for b in ones), r.randint(3, 25))), customer=ones[0]["customer"], amount_cents=sum(b["_net"] for b in ones) if amount is None else amount, reference=ones if named else []))
        for b in ones:
            b["_open"] = False
    three = {"raise", "stop", "asked", "dup", "dup_paid", "lump", "lump_short", "silent_two", "missing", "wrong", "raise_twice", "stop_undone", "credit_ok", "credit_wrong", "over", "part", "unpaid"}
    for i, k in enumerate(spec):
        n = 1 if not has("parts") or (k == "plain" and has("combo") and r.random() < .6) else r.choice([3, 4, 6])
        start = f"2027-0{1 if k in three else r.randint(1, 2)}-{r.randint(2, 28):02d}"
        start = {"day30": "2027-03-02", "day29": "2027-03-03"}.get(k, start) if has("parts") else start
        d = dict(deal_id=f"D{i + 1:03d}", customer=r.choice(customers) if per > 1 else customers[i], start_date=start, installments=n, amount_cents=n * r.randint(20000, 400000) + r.randint(1, max(1, n - 1)))
        deals.append(d)
        i, right, stop = d["deal_id"], split(d["amount_cents"], n), 99
        if k in ("raise", "raise_twice"):
            new = right[1] + r.randint(20, 90) * 100
            if k == "raise_twice":
                facts["first_change"][i] = (2, new + 7700)
                says.append(("Finance", f"{i} grew. From installment 2 on it is {new + 7700} cents per installment.", plus("2027-01-05", r.randint(0, 10))))
                says.append(("Finance", f"Correction on {i}: from installment 2 on it is {new} cents per installment.", plus("2027-01-20", r.randint(0, 10))))
            else:
                says.append(("Finance", f"{i} grew. From installment 2 on it is {new} cents per installment."))
            facts["change"][i] = (2, new)
            right.update({j: new for j in right if j >= 2})
        if k == "stop":
            stop = facts["stop"][i] = 2
            says.append(("Finance", f"We agreed to stop {i} after installment 2."))
        if k == "stop_undone":
            facts["first_stop"][i] = 2
            facts["change"][i] = (3, right[1])
            right.update({j: right[1] for j in right if j >= 3})
            says += [("Finance", f"We agreed to stop {i} after installment 2.", plus("2027-01-05", r.randint(0, 10))), ("Finance", f"{i} is not stopping after all. From installment 3 on it is {right[1]} cents per installment.", plus("2027-02-01", r.randint(0, 10)))]
        if k == "asked":
            facts["asked"][i] = (2, right[1] - 5000)
            says.append((r.choice(["Sales", "Support"]), f"I promised {i} a lower price, {right[1] - 5000} cents from installment 2 on. Can Finance sort that out?"))
        mine, skip = [], r.choice([1, 2, 3]) if n > 1 else 1
        for j in range(1, n + 1):
            when = due(start, j)
            if (has("parts") and when > TODAY) or j > stop or (k == "missing" and j == skip):
                continue
            if k == "void" and j == 1:
                bill(d, j, right[j] + r.choice([0, 999]), when, "void")
                if has("credit"):
                    notes.append(dict(invoice_id=bills[-1], amount_cents=500))
            b = bill(d, j, right[j] + (r.choice([-1, 1]) * r.choice([10, 90, 100, 900, 1000, 27, 990]) if k == "wrong" and j == min(n, skip) else 0), when)
            b["_net"] = b["amount_cents"]
            if k.startswith("credit") and j == 1:
                extra = r.randint(5, 80) * 100
                b["amount_cents"] += extra
                off = extra if k == "credit_ok" else extra + r.choice([-1, 1]) * r.randint(1, 4) * 100
                notes.append(dict(invoice_id=b, amount_cents=off))
                b["_net"] = b["amount_cents"] - off
            mine.append(b)
        if k.startswith("dup"):
            again = bill(d, 1, mine[0]["amount_cents"], plus(mine[0]["issue_date"], 6))
            again.update(_net=0, _after=mine[0])
            if has("pay") and k == "dup_paid":
                pay(again, mine[0]["amount_cents"])
        if not has("pay"):
            continue
        for j, b in enumerate(mine):
            if k in ("day30", "day29") or (k == "unpaid" and j == 0) or (k.startswith("lump") and j < 2) or (k == "silent_two" and j < 2):
                b["_open"] = False
            elif k == "part" and j == 0:
                pay(b, b["_net"] // 3), pay(b, b["_net"] // 4)
            elif k == "over" and j == 0:
                pay(b), pay(b, 12345)
            elif k == "silent_one" and j == 0:
                pay(b, named=False)
        if k.startswith("lump"):
            pay(mine[:2], sum(b["_net"] for b in mine[:2]) - (7000 if k == "lump_short" else 0))
        if k == "silent_two":                                      # two equal invoices fit, so the payment can't be placed
            pay(mine[0], named=False)
    if has("pay"):
        left = [b for b in bills if b["_open"] and "_net" in b and "_after" not in b]
        if has("combo"):
            by = {}
            for b in left:                                                         # one invoice from each deal, with an amount no other invoice of the customer has
                if sum(x["customer"] == b["customer"] and x.get("_net") == b["_net"] for x in bills) == 1:
                    by.setdefault(b["customer"], {}).setdefault(b["deal_id"], b)
            groups = [r.sample(list(v.values()), min(len(v), r.choice([2, 3]))) for v in by.values() if len(v) > 1]
            for g in r.sample(groups, max(1, min(len(groups), size // 16))):
                pay(g, named=False)
        for b in left:
            if b["_open"] and (b["issue_date"] <= "2027-03-05" or r.random() < .5):
                pay(b)
        if has("silent"):
            pay(bills[0], 4321, named=False)
    r.shuffle(bills)
    for b in [b for b in bills if "_after" in b]:                             # the repeat must carry the higher id
        i, j = bills.index(b), bills.index(b["_after"])
        if i < j:
            bills[i], bills[j] = bills[j], bills[i]
    wide = max(3, len(str(len(bills))))
    for i, b in enumerate(bills):
        b["invoice_id"] = f"I{i + 1:0{wide}d}"
    pays.sort(key=lambda p: p["date"])
    for i, p in enumerate(pays):
        p["payment_id"] = f"P{i + 1:0{wide}d}"
        ids = [b["invoice_id"] for b in p["reference"]]
        p["reference"] = r.choice(["invoice {}", "{}", "INV {}", "payment for {}"]).format(" and ".join(ids)) if ids else r.choice(["", "bank transfer", "thank you", "services"])
    for x in notes:
        x["invoice_id"] = x["invoice_id"]["invoice_id"]
    r.shuffle(deals)
    drop = [] if has("parts") else ["installments", "installment", "start_date", "issue_date"]
    drop += [] if has("void") else ["status"]
    clean = lambda rows: [{k: v for k, v in x.items() if k[0] != "_" and k not in drop} for x in rows]
    out = dict(deals=clean(deals), invoices=clean(bills))
    if has("credit"):
        out["credit_notes"] = [dict(credit_note_id=f"N{i + 1:03d}", **x) for i, x in enumerate(notes)]
    if has("pay"):
        out["payments"] = pays
    if has("messages"):
        says += [("Support", f"The customer on {r.choice(deals)['deal_id']} says they already paid everything."), ("Finance", "Please don't chase anything that is less than 30 days old.")]
        out["messages"] = mail(r, says, "2027-01-29", "2027-03-30")
    return dict(out, _facts=facts)


def key(t, **off):
    """The right findings. Each option in off switches one rule off, to make a realistic wrong answer."""
    on = lambda name: not off.get(name)
    f, inv, net, first, paid, out = t["_facts"], {}, {}, {}, {}, []
    say = lambda kind, rec, cents: out.append(dict(type=kind, record=rec, cents=cents))
    credit = {}
    for n in t.get("credit_notes", []):
        credit[n["invoice_id"]] = credit.get(n["invoice_id"], 0) + n["amount_cents"]
    for b in sorted(t["invoices"], key=lambda b: b["invoice_id"]):
        i, k = b["invoice_id"], (b["deal_id"], b.get("installment", 1))
        if b.get("status") == "void" and on("void"):
            continue
        inv[i], net[i] = b, b["amount_cents"] - (credit.get(i, 0) if on("credit") else 0)
        if k in first:
            if on("dup"):
                net[i] = 0
                say("duplicate", i, 0)
        else:
            first[k] = i
    main = set(first.values()) if on("dup") else set(inv)
    for d in t["deals"]:
        i, n = d["deal_id"], d.get("installments", 1)
        right = split(d["amount_cents"], n) if on("remainder") else {k: d["amount_cents"] // n for k in range(1, n + 1)}
        change, stop = f["change"].get(i), f["stop"].get(i, 99)
        if not on("replaced"):
            change, stop = f["first_change"].get(i, change), f["first_stop"].get(i, stop)
        if not on("messages"):
            change, stop = None, 99
        if not on("sender"):
            change = f["asked"].get(i, change)
        for k, a in right.items():
            a = change[1] if change and k >= change[0] else a
            if k > stop:
                continue
            if (i, k) not in first:
                if "start_date" not in d or due(d["start_date"], k) <= TODAY:
                    say("missing", f"{i}-{k}" if "start_date" in d else i, a)
            elif net[first[i, k]] != a:
                say("wrong_amount", first[i, k], net[first[i, k]] - a)
    if "payments" not in t:
        return dict(findings=out)
    theirs = {}
    for i in sorted(main):
        theirs.setdefault(inv[i]["customer"], []).append(i)
    for p in sorted(t["payments"], key=lambda p: p["payment_id"]):
        named, left = [w for w in p["reference"].split() if w in inv], p["amount_cents"]
        if not named:
            mine = theirs.get(p["customer"], [])
            fits = [[i] for i in mine if net[i] == left]
            if not fits and "_combo" in t and on("combo"):
                fits = [list(c) for n in (2, 3) for c in itertools.combinations(mine, n) if sum(net[i] for i in c) == left]
            if len(fits) != 1 and (on("guess") or not fits):
                say("unmatched", p["payment_id"], left)
                continue
            for i in fits[0]:
                paid[i] = paid.get(i, 0) + net[i]
            continue
        named = named if on("lump") else named[:1]
        for i in named[:-1]:
            x = min(left, max(0, net[i] - paid.get(i, 0)))
            paid[i] = paid.get(i, 0) + x
            left -= x
        paid[named[-1]] = paid.get(named[-1], 0) + left
    for i in inv:
        owed = net[i] - paid.get(i, 0)
        if owed > 0 and i in main and (day(TODAY) - day(inv[i]["issue_date"])).days >= (30 if on("day30") else 31):
            say("unpaid", i, owed)
        if owed < 0:
            say("overpaid", i, -owed)
    return dict(findings=out)


# mistake: the feature it needs
MISTAKES = {"void": "void", "credit": "credit", "dup": "dup", "remainder": "parts", "messages": "messages", "sender": "messages", "replaced": "replaced", "lump": "pay", "day30": "pay", "guess": "silent", "combo": "combo"}


def make(level, seed):
    t = generate(level, seed)
    if "combo" in setup(level)[2]:
        t["_combo"] = True
    return t
