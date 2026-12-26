#!/usr/bin/env python3
"""Solve the invoice rules and inline files in a supplied Markdown prompt.

Python 3.9+, standard library only. No dataset names or stored answers are used.
Ambiguous extensions such as a monthly date that does not exist are rejected
instead of silently inventing a business rule.
"""

import csv
import io
import itertools
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path


def id_order(value):
    """Compare the numeric parts of identifiers numerically, including >999."""
    return tuple((1, int(p)) if p.isdigit() else (0, p)
                 for p in re.split(r"(\d+)", value) if p)


def parse_prompt(text):
    rules = text.split("## Rules\n", 1)[1].split("## Answer", 1)[0]
    parts = re.split(r"^### ([^\n]+)\n", text.split("## Files\n", 1)[1],
                     flags=re.MULTILINE)
    files = {parts[i].strip(): parts[i + 1].strip()
             for i in range(1, len(parts), 2)}
    tables = {}
    for name, content in files.items():
        if name.endswith(".csv"):
            rows = list(csv.DictReader(io.StringIO(content)))
            for row in rows:
                for key in ("amount_cents", "installments", "installment"):
                    if key in row:
                        row[key] = int(row[key])
            tables[name] = rows
    return rules, files, tables


def unique_index(rows, key):
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Repeated primary identifier: " + key)
    return result


def finance_changes(messages, deals, latest_only):
    parsed = []
    for position, line in enumerate(messages.splitlines()):
        if not line.strip():
            continue
        match = re.fullmatch(r"\[(\d{4}-\d{2}-\d{2})\] ([^:]+): (.*)", line)
        if not match:
            raise ValueError("Unrecognized message format")
        when, sender, body = match.groups()
        if sender != "Finance":
            continue
        # Message senders are taken from the header, not mentions in the body.
        mentioned = [d for d in deals
                     if re.search(r"(?<!\w)" + re.escape(d) + r"(?!\w)", body)]
        if not mentioned:
            # The supplied general reminder agrees with the explicit age rule.
            # It changes no deal. Deal-changing Finance prose must parse below.
            if re.fullmatch(r"Please don't chase anything that is less than "
                            r"30 days old\.", body):
                continue
            raise ValueError("Unrecognized Finance instruction: " + body)
        if len(mentioned) != 1:
            raise ValueError("Finance message concerns multiple deals")
        deal_id = mentioned[0]
        amount = re.search(r"\bfrom installment (\d+) on it is (\d+) "
                           r"cents per installment\b", body, re.IGNORECASE)
        stop = re.search(r"\bstop " + re.escape(deal_id) +
                         r" after installment (\d+)\b", body, re.IGNORECASE)
        if not amount and not stop:
            raise ValueError("Unrecognized Finance deal change: " + body)
        change = {}
        if amount:
            change["rate_from"], change["rate"] = map(int, amount.groups())
        if stop:
            change["stop_after"] = int(stop.group(1))
        parsed.append((date.fromisoformat(when), position, deal_id, change))
    changes = {}
    dates = {}
    for when, _, deal_id, change in sorted(parsed):
        if latest_only:
            if dates.get(deal_id) == when:
                raise ValueError("Latest Finance message tied on date: " + deal_id)
            # The latest message replaces the whole earlier instruction.
            changes[deal_id] = change
        else:
            changes.setdefault(deal_id, {}).update(change)
        dates[deal_id] = when
    return changes


def due_date(start, installment):
    start = date.fromisoformat(start)
    month_index = start.year * 12 + start.month - 1 + installment - 1
    year, month = divmod(month_index, 12)
    # The rules give no fallback for, for example, February 31.
    return date(year, month + 1, start.day)


def infer_payment(candidates, net, amount, allow_sets):
    """A unique single takes priority; otherwise require a unique 2/3-set."""
    singles = [iid for iid in candidates if net[iid] == amount]
    if singles:
        return tuple(singles) if len(singles) == 1 else None
    if not allow_sets:
        return None
    found = None
    for size in (2, 3):
        for group in itertools.combinations(candidates, size):
            if sum(net[iid] for iid in group) == amount:
                if found is not None:
                    return None
                found = group
    return found


def solve(text):
    rules, files, tables = parse_prompt(text)
    allowed = set(re.findall(r"^- ([a-z_]+):", rules, re.MULTILINE))
    today_match = re.search(r"Today is (\d{4}-\d{2}-\d{2})", rules)
    today = date.fromisoformat(today_match.group(1)) if today_match else None
    monthly = "A deal is billed in monthly installments." in rules
    ignore_void = "Ignore invoices with status = void" in rules
    deals = unique_index(tables["deals.csv"], "deal_id")
    all_invoices = unique_index(tables["invoices.csv"], "invoice_id")
    invoices = {iid: row for iid, row in all_invoices.items()
                if not (ignore_void and row.get("status") == "void")}
    changes = {}
    if "messages.txt can change a deal" in rules:
        changes = finance_changes(files.get("messages.txt", ""), deals,
                                  "only its latest message" in rules)

    def expected(deal_id, installment):
        deal = deals[deal_id]
        if not monthly:
            return deal["amount_cents"]
        if not 1 <= installment <= deal["installments"]:
            raise ValueError("Invoice installment outside deal schedule")
        change = changes.get(deal_id, {})
        if installment > change.get("stop_after", deal["installments"]):
            raise ValueError("Rules do not price an invoice after a deal stops")
        if "rate" in change and installment >= change["rate_from"]:
            return change["rate"]
        base = deal["amount_cents"] // deal["installments"]
        return (deal["amount_cents"] - base * (deal["installments"] - 1)
                if installment == deal["installments"] else base)

    groups = defaultdict(list)
    for iid, row in invoices.items():
        if row["deal_id"] not in deals:
            raise ValueError("Invoice refers to an unknown deal")
        groups[(row["deal_id"], row.get("installment", 1))].append(iid)
    duplicates = set()
    if "duplicate" in allowed:
        for ids in groups.values():
            duplicates.update(sorted(ids, key=id_order)[1:])
    credits = defaultdict(int)
    if "An invoice's net amount is its amount minus its credit notes" in rules:
        for note in tables.get("credit_notes.csv", []):
            if note["invoice_id"] not in all_invoices:
                raise ValueError("Credit note refers to an unknown invoice")
            credits[note["invoice_id"]] += note["amount_cents"]
    net = {iid: (0 if iid in duplicates else row["amount_cents"] - credits[iid])
           for iid, row in invoices.items()}
    findings = []

    def add(kind, record, cents):
        if kind in allowed:
            findings.append({"type": kind, "record": record, "cents": cents})

    for deal_id, deal in deals.items():
        count = deal["installments"] if monthly else 1
        count = min(count, changes.get(deal_id, {}).get("stop_after", count))
        for installment in range(1, count + 1):
            if monthly and due_date(deal["start_date"], installment) > today:
                continue
            if not groups.get((deal_id, installment)):
                record = "%s-%d" % (deal_id, installment) if monthly else deal_id
                add("missing", record, expected(deal_id, installment))
    for iid, row in invoices.items():
        if iid in duplicates:
            add("duplicate", iid, 0)
        else:
            difference = net[iid] - expected(row["deal_id"], row.get("installment", 1))
            if difference:
                add("wrong_amount", iid, difference)

    paid = defaultdict(int)
    if "A payment that names invoices in its reference" in rules:
        by_customer = defaultdict(list)
        for iid, row in invoices.items():
            if iid not in duplicates:
                by_customer[row["customer"]].append(iid)
        # Match identifiers as whole tokens, preserving reference order.
        alternatives = [re.escape(iid) for iid in all_invoices]
        alternatives.append(r"I\d+")  # Detect unknown invoice-shaped references.
        reference_pattern = re.compile(r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)")
        cache = {}
        payments = tables.get("payments.csv", [])
        unique_index(payments, "payment_id")
        for payment in sorted(payments, key=lambda row: id_order(row["payment_id"])):
            amount = payment["amount_cents"]
            named = reference_pattern.findall(payment["reference"])
            if named:
                if any(iid not in invoices for iid in named):
                    raise ValueError("Payment names a void or unknown invoice")
                remainder = amount
                for iid in named:
                    allocation = min(remainder, max(0, net[iid] - paid[iid]))
                    paid[iid] += allocation
                    remainder -= allocation
                paid[named[-1]] += remainder
            else:
                if "A payment that names no invoice" not in rules:
                    raise ValueError("Prompt gives no rule for an unnamed payment")
                key = (payment["customer"], amount)
                if key not in cache:
                    cache[key] = infer_payment(by_customer[key[0]], net, amount,
                                               "sets of two or three" in rules)
                matched = cache[key]
                if matched is None:
                    add("unmatched", payment["payment_id"], amount)
                else:
                    for iid in matched:
                        # Use full net amounts even if an earlier payment paid it.
                        paid[iid] += net[iid]
        age_match = re.search(r"issued (\d+) or more days before today", rules)
        age = int(age_match.group(1)) if age_match else None
        for iid, row in invoices.items():
            owed = net[iid] - paid[iid]
            if (iid not in duplicates and owed > 0 and age is not None
                    and (today - date.fromisoformat(row["issue_date"])).days >= age):
                add("unpaid", iid, owed)
            if owed < 0:
                add("overpaid", iid, -owed)
    findings.sort(key=lambda finding: (finding["type"], id_order(finding["record"])))
    return {"findings": findings}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 solve.py <prompt.md>")
    result = solve(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
