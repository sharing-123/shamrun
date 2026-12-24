# Contributing

```
pip install -e ".[test]"
pytest -n auto
```

A new null needs a sentence stating the hypothesis it tests, a test showing what it moves and what it leaves alone, and a case where it refuses to run. A new warning needs one dataset that must trigger it and one that must not. A warning that fires on ordinary data is treated as a bug.

`python showcase/evidence.py` rewrites the numbers in the README. Run it when a change could move them.
