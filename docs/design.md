# Design on one page

```
shamrun -n 50 --data train.csv --target y --claim "accuracy >= 0.7" --metric accuracy \
        -- python pipeline.py {data}
```

```python
from shamrun import sham

@sham(target="y", n=50, claim=lambda r: r["p"] < 0.05)
def analyse(df): ...

analyse.audit(df)
```

shamrun runs the command once on the real file and n times on copies whose signal has been destroyed. The user's file is never written to.

## Nulls

| `--null` | What moves | Hypothesis tested | Needs |
|---|---|---|---|
| `permute` | the target, across all rows | target independent of every other column, rows exchangeable | nothing |
| `within` | the target, inside each block | independence given the block | `--block` |
| `cluster` | labels of whole clusters, or whole blocks between clusters of equal size when the target varies inside them | independence, clusters exchangeable | `--cluster` |
| `shift` | the target, by a circular offset | independence of stationary series | nothing, `--time` if the file is out of order |
| `chunks` | runs of consecutive rows | independence once dependence is shorter than a chunk | `--length` |
| `residual` | residuals of the target after a linear fit on covariates | no effect beyond the covariates, approximate | `--covariates` |
| `noise` | the target, replaced by draws with matching mean and spread | target is pure noise | numeric target |

A plain `permute` draws a warning when a column looks like a repeated identifier or when the target is autocorrelated in file order. The warning names the column, gives the number that triggered it and suggests the null to use.

## What it reports

The false finding rate is the share of sham runs that made the claim, with a two-sided 95% Clopper-Pearson interval. Zero out of 20 therefore prints an upper limit of 16.8%, or 13.9% one-sided. If `--metric` is given, the real value is placed against the sham values with p = (b+1)/(m+1).

The two numbers can disagree and both are shown. A leaky script claims a finding on every sham, yet its real score may still be ordinary among the shams.

A failed sham run is reported as failed and never counted as "no finding". The report gives the range the rate could take if every failed run had gone either way.

## Decisions

A claim comes from a rule over JSON output, a regular expression, or an exit code. Rules are parsed by a small grammar and never passed to `eval`. An LLM judge is left out of the first version.

## Safeguards

If every sham returns output identical to the real run, shamrun says that the program probably never read `{data}`. File and folder names do not reveal which copy is a sham, since an agent can read them. Results are cached by seed, command and data hash, so an interrupted audit resumes. `--max-cost` needs a cost reported by the command and stops launching runs once the limit would be passed.

`--json` prints the report for machines. Exit code 1 means the lower limit of the false finding rate is above `--max-rate`. Exit code 0 means that was not shown, and `--strict` turns it into a demand that the upper limit be below the rate. Exit code 2 means the audit could not be completed.
