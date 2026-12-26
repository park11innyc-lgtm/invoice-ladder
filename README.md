# Invoice ladder: how small a model can you use before it starts making things up?

Made-up company books, nine levels of difficulty, one question: which invoices are wrong? Every answer is graded to the cent.

## Results
| Same 35 datasets for both models | Cheaper model | Opus 5.6 | Cost per try |
|---|---|---|---|
| Level 3: 30 deals, simple rules | Haiku 5.5, 35 of 35 | 35 of 35 | $0.00035 against $0.0078 (about 22 times cheaper) |
| Level 7: 80 deals, installments, credit notes, messy payments | Sonnet 5.6, 35 of 35 | 35 of 35 | $0.046 against $0.068 (about a third cheaper) |

Haiku stopped being reliable at level 4. That level also has 30 deals, but adds monthly installments and credit notes, which takes it from 33 invoices to about 80. The test can't say whether the new rules or the extra invoices did it.

| Tries passed | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|
| Haiku 5.5 | 8/8 | 8/8 | 8/8 | 4/8 | 6/8 | 5/8 | 6/8 | 1/8 | 0/5 |
| Sonnet 5.6 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | not run | not run |
| Opus 5.6 | 8/8 | 8/8 | 8/8 | 8/8 | 7/8 | 8/8 | 8/8 | not run | not run |

At levels 4 to 7, Haiku failed 11 of 32 tries. In 7 of those 11 it reported a problem on an invoice that had nothing wrong with it. In 3 it left out a real problem, and one of those 3 answers was cut off.

## Limits
- Made-up data and one kind of task. The models had no tools, only the prompt, at medium effort.
- 35 of 35 means a true pass rate of at least about 92% (95% confidence). It doesn't prove two models are equal.
- Levels 4 to 6 were tried 8 times per model, so those rates are rough.
- Most of Haiku's misses at levels 8 and 9 (10 of 12) were answers cut off at the length limit, so they say little about its reasoning.
- Costs are half-price batch rates from December 25, 2026.
- If a task's rules can be written as code, code is the better tool. `second_solver.py` gets these right for free.

## How it was checked
The pass rules were set before any model ran. A different company's AI model then wrote its own solver from the prompts alone, without seeing the answer key. Its grades match the key's on all 321 saved answers, and `test_ladder.py` reruns that check.

## Run it
Python 3.9 or later, nothing to install.
```
python3 check.py results           regrade every saved answer
python3 check.py prompt 4 301      print a new test for your own model
python3 check.py grade 4 301 answer.txt   save your model's reply as answer.txt first
python3 test_ladder.py
```
Change the last number for a fresh dataset. That's how you find out where your own model stops being reliable.

AI agents wrote the code under Parker Levin's direction. MIT license.
