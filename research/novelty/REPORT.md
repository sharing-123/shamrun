# Is there room for shamrun

Searched on 24 December 2026 across GitHub, PyPI, arXiv and the web.

placebokit, scikit-learn, DoWhy and nullgarden were run on a shared example, reported below. What is said about stat-genie, nullcheck and tokio-ai comes from their documentation or source and has not been measured.

## What already exists

| Project | What it does | Where it stops |
|---|---|---|
| [placebokit](https://github.com/prashant7799/placebokit) | Negative controls for a model, given a `fit` and a `score` function. Block shuffles, (k+1)/(B+1) p-values, pytest helpers | Works in process on one train and test split. Its README says it cannot see steps fitted outside `fit`, and names feature selection before the split as an example |
| [nullgarden](https://github.com/Jacob-Met/nullgarden) | Batch and subject aware controls with a web interface, in Node | Reruns its own fixed classifier, top 20 features and diagonal LDA. It does not take your pipeline |
| [stat-genie](https://github.com/zachrewolinski/stat-genie) | Research code for arXiv 2604.11003 | Built around one benchmark and Codex. No licence file, so nothing may be copied from it |
| scikit-learn `permutation_test_score` | Permutation p-value for an estimator | Needs the whole pipeline to be an estimator |
| DoWhy placebo refuter | Replaces a treatment and re-estimates an effect | Needs a causal model, not a program |
| [nullcheck](https://pypi.org/project/nullcheck/) | Finds look-ahead by rerunning feature code on truncated history | A different fault, and no null distribution |
| [tokio-ai](https://pypi.org/project/tokio-ai/) | Deflated Sharpe and overfitting checks for backtests | Trading returns only |

placebokit is the closest by a distance. It shares the vocabulary, the p-value and the block shuffle, so none of those can be presented as new.

## Papers

[Sanity Checks for Agentic Data Science](https://arxiv.org/abs/2604.11003) by Rewolinski and colleagues runs an agent on data with the signal removed and compares its answers with those on real data. That is the method shamrun would package, and it must be credited in the README. Their checks are a bootstrap test on a 0 to 100 answer and an overlap coefficient, and their null shuffles every column independently. They list nulls that preserve covariate structure and early stopping as future work.

[Controlling False Discoveries via Auditing Scientific Agents](https://arxiv.org/abs/2612.23740), posted this month, tests claims on data withheld from the agent. It decides which claims to keep. shamrun would measure how often the process makes a claim when there is nothing to find, so the two answer different questions.

## The sentence

placebokit asks whether a model beats placebos inside a function you hand it. shamrun reruns the whole program, whatever language it is written in, on data with the signal destroyed and counts how often the program still announces a finding.

The example is a script that picks 20 features on every row and then cross-validates. The data are synthetic noise, 80 rows by 1000 columns with seed 0, so any finding is false.

| Check | Real score | Result |
|---|---|---|
| scikit-learn on the matrix the script selected | 0.850 | p = 0.01, looks real |
| placebokit on the same matrix, ShuffledLabels | 0.708 | p = 0.02, placebo beaten |
| placebokit on the same matrix, PermutedWeights | 0.708 | p = 0.04, placebo beaten |
| scikit-learn after rewriting the script as a Pipeline | 0.438 | p = 0.76 |
| DoWhy 0.14 placebo refuter on the strongest noise column | effect p = 0.002 | refuter passes the effect, its p = 0.45 |
| nullgarden with its own classifier | AUC 0.451 | "Mostly shortcut", and the script is never involved |
| Whole script rerun on 40 permuted copies | 0.850 | p = 0.59, sham mean 0.854, all 40 shams reach 0.70 |

placebokit scores a single 24 row test set, which is why its real score differs. It behaved as its README says it will. Moving the selection inside `fit` should let it see the fault, and scikit-learn caught it once the script was rewritten. Both need the author to know where the fault lies. The rerun needed no change to the script.

This is one dataset and one seed. `compare.py` reproduces it. The last row comes from a loop inside that file, written before shamrun existed. DoWhy was given a causal question about one selected column, which is the closest thing it accepts. nullgarden was right about its own model and has no way to accept another.

## Name

`shamrun` returned 404 on PyPI. GitHub has two unrelated repositories with similar names, ShamRunner and shamruneRobotVacuum.
