"""Print a prompt, or grade an answer.

  python3 check.py prompt <level> <seed>
  python3 check.py grade <level> <seed> <answer file>
  python3 check.py results          regrade every saved answer and print the table
"""
import csv, functools, io, json, sys
from collections import defaultdict
from pathlib import Path
import invoices

HERE = Path(__file__).parent


def to_csv(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def parse(text):
    """Return the JSON object in an answer, or None. One surrounding code fence is allowed."""
    text = text.strip()
    if text.startswith("```") and text.endswith("```") and "\n" in text:
        text = text.split("\n", 1)[1][:-3]

    def no_repeats(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("repeated key")
        return dict(pairs)
    try:
        value = json.loads(text, object_pairs_hook=no_repeats)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def canon(value):
    """Order-free form for lists; keeps types apart, so 1, 1.0, true and "1" all differ."""
    if isinstance(value, dict):
        return ("dict", tuple(sorted((k, canon(v)) for k, v in value.items())))
    if isinstance(value, list):
        return ("list", tuple(sorted((canon(v) for v in value), key=repr)))
    return (type(value).__name__, value)


@functools.lru_cache(maxsize=8)
def data(level, seed):
    return invoices.make(level, seed)


def prompt(level, seed):
    files = "\n".join(f"### {k}.txt\n{v}" if isinstance(v, str) else f"### {k}.csv\n{to_csv(v)}" for k, v in data(level, seed).items() if k[0] != "_")
    return f"""# {invoices.TITLE}

Apply the rules to the files below.

## Rules
{invoices.policy(level)}

## Answer
Reply with one JSON object and nothing else:
{invoices.answer_format(level)}
The order of the list doesn't matter.

## Files
{files}"""


def grade(level, seed, text):
    got = parse(text)
    return got is not None and canon(got) == canon(invoices.key(data(level, seed)))


def answers():
    return [json.loads(x) for x in (HERE / "answers.jsonl").read_text().splitlines()]


def passed(x):
    """An answer cut off at the length limit counts as a miss."""
    return not x["cut_off"] and grade(x["level"], x["seed"], x["answer"])


def table():
    t = defaultdict(list)
    for x in answers():
        t[x["round"], x["level"], x["model"]].append((passed(x), x["cut_off"], x["cost_usd"]))
    return t


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["prompt"] and len(a) == 3:
        print(prompt(int(a[1]), int(a[2])))
    elif a[:1] == ["grade"] and len(a) == 4:
        print("right" if grade(int(a[1]), int(a[2]), Path(a[3]).read_text()) else "wrong")
    elif a == ["results"]:
        for (r, l, m), v in sorted(table().items()):
            print(f"{r:8} level {l}  {m:18} {sum(x[0] for x in v):2}/{len(v):2}  cut off {sum(x[1] for x in v)}  ${sum(x[2] for x in v) / len(v):.5f} each")
    else:
        sys.exit(__doc__)
