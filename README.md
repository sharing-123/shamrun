<p align="center"><img src="assets/banner.webp" width="100%" alt="Two astronomical clocks, one copper and one silver, striking together"></p>

# shamrun

[![CI](https://github.com/sharing-123/shamrun/actions/workflows/ci.yml/badge.svg)](https://github.com/sharing-123/shamrun/actions/workflows/ci.yml) ![Python 3.11 to 3.14](https://img.shields.io/badge/python-3.11%20to%203.14-c8562f) ![MIT licence](https://img.shields.io/badge/licence-MIT-8a929f)

shamrun reruns your whole pipeline on data with the signal destroyed and counts how often it still finds something.

[Try it](#try-it) · [Your own pipeline](#your-own-pipeline) · [Choosing the null](#choosing-the-null) · [Measurements](#what-was-measured) · [Limits](#limits) · [Site](https://sharing-123.github.io/shamrun/)

<picture><source media="(prefers-color-scheme: light)" srcset="assets/stats-light.svg"><img src="assets/stats-dark.svg" width="100%" alt="Headline measurements"></picture>

<img src="assets/journey.webp" width="100%" alt="One flight past all seven scenes">

The same flight runs live on [the site](https://sharing-123.github.io/shamrun/), where scrolling moves the camera.

## Try it

```
pip install shamrun
shamrun demo
```

The demo writes a file of pure noise, 80 rows by 1,000 columns, and audits two scripts on it. The first picks its 20 best columns and then cross-validates. It reports an accuracy of 86%, which would please most people. Then it reports about the same on shuffled labels, every time.

<img src="assets/report.webp" width="100%" alt="The report being printed">

The second script picks the columns inside each fold. On the same noise it scores 40%, and 1 of 40 shams gets past the 70% mark. The repair is a matter of moving one step.

<img src="assets/bells.webp" width="100%" alt="Forty copper bells strike, and one silver bell">

## Your own pipeline

Anything that takes a data file and prints an answer can be audited. It may be a Python script, an R script, a binary or an agent. Put `{data}` where the file name goes.

```
shamrun -n 50 --data train.csv --target y --claim "p < 0.05" -- Rscript analysis.R {data}
```

The claim is a rule over the JSON that the program prints, such as `"auc >= 0.7 and n > 30"` or `"verdict == supported"`. Programs that print prose can use `--claim-regex`, and `--claim-exit` reads the exit code. With `--metric auc` the real score is also placed among the sham scores, which gives a permutation p-value of (b + 1) / (m + 1).

Inside Python there is a decorator, and the function itself stays as it was.

```python
from shamrun import sham

@sham(target="y", claim=lambda out: out["p"] < 0.05, n=200)
def analyse(df):
    ...

print(analyse.audit(df))
```

Runs go in parallel and are saved as they finish, so an interrupted audit picks up where it stopped. Changing the claim afterwards costs nothing, because the saved output is read again. For agents that charge by the call, `--cost usd --max-cost 5` reads what each run cost and starts no run that could take the total past the limit, judging by the dearest run so far.

`--json` prints everything for a machine. The exit code is 1 when the false finding rate is demonstrably above `--max-rate`, which is 5% unless you say otherwise. Add `--strict` in CI to demand proof that it is below.

## Choosing the null

Shuffling the target one row at a time is right when rows are independent, and wrong for repeated measurements and time series. It breaks dependence that the real data has, and a bad analysis then passes.

<img src="assets/platters.webp" width="100%" alt="Beads shuffled singly on one plate and as whole patients on the other">

Here are 24 patients with 10 readings each, analysed as if they were 240 people. Under row shuffling the analysis shows 4.8% false findings and looks fine. Shuffle whole patients and it shows 55.2%. Correlating two unrelated drifting series does the same thing, with 6.3% under row shuffling and 78.6% under a circular shift. In both cases shamrun prints a warning that names the column or the autocorrelation and suggests the null to use.

| `--null` | What it moves | What it tests |
|---|---|---|
| `permute` | the target, over all rows | the target is unrelated to every other column |
| `within` | the target, inside each `--block` | the same, given the block |
| `cluster` | whole units named by `--cluster` | the same, when a patient or a site is the real unit |
| `shift` | the target, by a circular offset | two stationary series are unrelated |
| `chunks` | runs of `--length` rows | the same, when dependence is shorter than a chunk |
| `residual` | residuals after a linear fit on `--covariate` | nothing beyond the covariates matters, approximately |
| `noise` | the target, replaced by random draws | the target is noise |

If several columns belong to the outcome, such as a survival time and its event flag, repeat `--target` and they move together.

## What was measured

<img src="assets/columns.webp" width="100%" alt="Six pairs of glass columns filled to their false finding rates">

Six analyses with a well known flaw were audited beside their repairs, each on 1,000 shams of synthetic noise. Dots are rates, bars are 95% Clopper-Pearson intervals.

<picture><source media="(prefers-color-scheme: light)" srcset="assets/rates-light.svg"><img src="assets/rates-dark.svg" width="100%" alt="False finding rate of twelve analyses"></picture>

One dataset can be lucky, so the sound analyses were repeated on 20 fresh ones. Their false finding rates came out between 2.5% and 5.6%. The p-values were checked in the same spirit. Over 1,000 audits of data without signal, 5.3% fell at or below 0.05, with a standard error of 0.7%.

<img src="assets/horn.webp" width="100%" alt="A copper horn whose radius is the upper limit after n clean runs">

A clean sheet proves less than it seems to. If none of 20 shams claims a finding, the true rate could still be 16.8%, and it takes 72 clean runs before the interval drops below 5%. The report always prints that upper limit.

<img src="assets/signal.webp" width="100%" alt="999 silver beads in a heap and one amber gem far to the right">

A test that condemns everything would be useless, so there is a dataset with a real signal too. On breast tumour measurements from 569 patients a simple classifier reached 95.1%. The best of 999 shuffled copies reached 62.5%.

shamrun itself added 37 ms to each run of an 80 by 1,001 table on the laptop that made these numbers. The true cost is your own pipeline, multiplied by the number of shams.

<details>
<summary>The site on a phone</summary>
<p align="center"><img src="assets/phone.webp" width="320" alt="The same scenes on a narrow screen"></p>
</details>

## How it works

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#1a110d", "primaryTextColor": "#f4eee8", "primaryBorderColor": "#ec8259", "lineColor": "#a88", "fontSize": "15px"}}}%%
flowchart LR
  A[your file] --> B[a faithful copy]
  A --> C[n copies with the<br>target scrambled]
  B --> D[your command]
  C --> D
  D --> E{did it claim<br>a finding}
  E --> F[false finding rate<br>and its interval]
  E --> G[real score among<br>the sham scores]
```

CSV cells are handled as text, so `007` and `1.10` reach your program as they were written and only the target moves. The original file is never written to. Folder names are random and shams keep the original file name, because an agent can read a path. Nothing leaves your machine unless your own command sends it. The outputs of your program are kept in `.shamrun`, so treat that folder like the data, or pass `--no-cache`.

A run that crashes, times out or prints something unreadable is reported as failed. It is never counted as a clean run, and the report says how far the rate could move if all the failed runs had gone the other way.

## Limits

A low rate says the procedure stays quiet when the target carries no information. It does not say the model is good, and it does not find leaks through the features. A column that secretly contains the answer makes the real score excellent and the shams ordinary.

The null has to suit the design, and the warnings are heuristics that can miss. `residual` is approximate and assumes linear effects. `shift` assumes the series are stationary, and a short series has few distinct shifts, which the report mentions.

If your program reads a file name written into its code, every run sees the same data. shamrun notices when all outputs are identical, but a program with random output can hide it. Saved runs are discarded when the script or the data changes and are kept when a module it imports changes, so use `--fresh` after editing one.

The audit of agents has been tested with scripted programs that report a cost. It has not been run against a commercial agent, and nothing here is a claim about one. A language model that has seen a public dataset during training may answer from memory whatever the labels say, which shows up as a high false finding rate.

## Where it comes from

Running an agent on data without signal is the method of Rewolinski and colleagues in [Sanity Checks for Agentic Data Science](https://arxiv.org/abs/2604.11003). Their checks compare whole distributions of answers. The p-value is the one from [Phipson and Smyth](https://doi.org/10.2202/1544-6115.1585), and `residual` follows [Freedman and Lane](https://doi.org/10.1080/07350015.1983.10509354).

[placebokit](https://github.com/prashant7799/placebokit) runs a wider set of placebos on a `fit` function you hand it, in one process, and is the better choice when your model fits that shape. scikit-learn has `permutation_test_score` for estimators. shamrun is for the case where the mistake may sit outside `fit`, or the program is not Python. A [comparison on one leaky script](research/novelty/REPORT.md) shows the difference.

## Reproduce it

```
pip install -e ".[test]"
python showcase/evidence.py     # the measurements, six minutes on a laptop
python showcase/figures.py      # the charts
python showcase/record.py       # the clips, needs Chrome, playwright and pillow
python showcase/readme.py       # this page
```

The breast tumour data is the Wisconsin diagnostic set by Wolberg, Street and Mangasarian, CC BY 4.0, as shipped with scikit-learn. All other data is synthetic with fixed seeds.
