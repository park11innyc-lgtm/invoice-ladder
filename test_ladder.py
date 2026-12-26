"""python3 test_ladder.py   (about 10 seconds, no model is called)"""
import json
import check, invoices, second_solver


def test_answer_key_and_common_mistakes():
    for level in range(1, 8):
        for seed in range(301, 304):
            right = invoices.key(check.data(level, seed))
            assert check.grade(level, seed, json.dumps(right))
            assert not check.grade(level, seed, json.dumps({"findings": right["findings"][1:]}))
            assert not check.grade(level, seed, "not json")


def test_second_solver_gives_the_same_grades():
    """second_solver.py was written by a different AI model from the prompts alone, without seeing the key."""
    for x in check.answers():
        other = second_solver.solve(check.prompt(x["level"], x["seed"]))
        same = check.canon(check.parse(x["answer"])) == check.canon(other) and not x["cut_off"]
        assert same == check.passed(x), (x["model"], x["level"], x["seed"])


def test_saved_table():
    t = {k: (sum(x[0] for x in v), len(v)) for k, v in check.table().items()}
    assert t["compare", 3, "claude-haiku-5-5"] == t["compare", 3, "claude-opus-5-6"] == (35, 35)
    assert t["compare", 7, "claude-sonnet-5-6"] == t["compare", 7, "claude-opus-5-6"] == (35, 35)
    assert [t["climb", n, "claude-haiku-5-5"] for n in range(4, 8)] == [(4, 8), (6, 8), (5, 8), (6, 8)]


if __name__ == "__main__":
    test_answer_key_and_common_mistakes(); test_second_solver_gives_the_same_grades(); test_saved_table(); print("ok")
