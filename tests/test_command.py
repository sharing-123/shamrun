import json
import sys
import threading
import time

import numpy as np
import pytest

from shamrun import ShamError, audit_command
from shamrun.cli import main

SUM = """
import csv, json, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
r = sum(float(a["x"]) * float(a["y"]) for a in rows) / len(rows)
print("log line"); print(json.dumps({"r": r, "hit": r > 0.5, "usd": 1.0}))
"""


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    x = np.repeat([-1, 1], 30)
    (tmp_path / "d.csv").write_text("x,y,code\n" + "\n".join(f"{v},{v},007" for v in x) + "\n", encoding="utf-8")

    def script(body, name="s.py"):
        (tmp_path / name).write_text(body, encoding="utf-8")
        return [sys.executable, name, "{data}"]
    box.path, box.script = tmp_path, script
    return box


def test_signal_is_found_and_shams_are_clean(box):
    before = (box.path / "d.csv").read_bytes()
    r = audit_command(box.script(SUM), "d.csv", "y", claim="hit", metric="r", n=20)
    assert r.real.finding and r.real.metric == 1.0 and r.findings == 0
    assert r.p == pytest.approx(1 / 21) and r.ci[1] == pytest.approx(0.1684, abs=1e-4)
    assert r.verdict == "undecided" and "72 runs" in str(r)
    assert (box.path / "d.csv").read_bytes() == before


def test_a_program_that_always_claims_is_caught(box):
    cmd = box.script("import sys; open(sys.argv[1]).read(); print('significant at last')")
    r = audit_command(cmd, "d.csv", "y", claim_regex="significant", n=10)
    assert r.findings == 10 and r.verdict == "excess" and "should not be trusted" in str(r)
    assert [w["code"] for w in r.warnings] == ["copy", "unmoved"]  # x is a copy of y in this file


def test_only_the_target_changes_in_the_copy(box):
    cmd = box.script("import csv,json,sys\nr=list(csv.reader(open(sys.argv[1])))\n"
                     "print(json.dumps({'other':[[a[0],a[2]] for a in r],'y':[a[1] for a in r],'hit':False}))")
    r = audit_command(cmd, "d.csv", "y", claim="hit", n=3)
    texts = [json.loads(x.__dict__["_text"]) for x in [r.real, *r.shams]]
    assert all(t["other"] == texts[0]["other"] for t in texts) and texts[0]["other"][1] == ["-1", "007"]
    assert len({tuple(t["y"]) for t in texts}) == 4
    assert all(sorted(t["y"]) == sorted(texts[0]["y"]) for t in texts)


def test_runs_resume_and_new_claims_cost_nothing(box):
    # one file for each run, because parallel appends to one file can overwrite each other on Windows
    count = SUM + "import uuid;open(f'ran-{uuid.uuid4()}','w').close()\n"
    cmd = box.script(count)
    audit_command(cmd, "d.csv", "y", claim="hit", n=5)
    r = audit_command(cmd, "d.csv", "y", claim="r > 0.9", n=8)
    assert len(list(box.path.glob("ran-*"))) == 9
    assert sum(x.cached for x in r.shams) == 5
    box.script(count + "# edited\n")
    audit_command(cmd, "d.csv", "y", claim="hit", n=2)
    assert len(list(box.path.glob("ran-*"))) == 12


def test_failed_runs_are_reported_and_never_counted_as_no(box):
    cmd = box.script(SUM.replace("print(\"log", "if r != 1 and r < 0: raise SystemExit('lost the plot')\nprint(\"log"))
    r = audit_command(cmd, "d.csv", "y", claim="hit", n=20)
    assert 0 < r.failed < 20 and len(r.usable) + r.failed == 20
    assert "lost the plot" in str(r) and "would lie between" in str(r)


def test_a_broken_real_run_stops_everything(box):
    with pytest.raises(ShamError, match="ZeroDivisionError"):
        audit_command(box.script("1/0"), "d.csv", "y", claim="hit", n=5)


def test_timeout_kills_the_run(box):
    cmd = box.script("import csv,sys,time\ny=[a['y'] for a in csv.DictReader(open(sys.argv[1]))]\n"
                     "if y!=sorted(y): time.sleep(60)\nprint('{\"hit\": true}')")
    t = time.time()
    r = audit_command(cmd, "d.csv", "y", claim="hit", n=2, timeout=2)
    assert r.failed == 2 and r.verdict == "failed" and time.time() - t < 30


def test_cost_limit_is_never_passed(box):
    r = audit_command(box.script(SUM), "d.csv", "y", claim="hit", cost="usd", max_cost=5, n=50, workers=3)
    assert len(r.shams) == 4 and r.to_dict()["cost"] == 5 and "Stopped" in str(r)


def test_exit_codes_can_carry_the_claim(box):
    cmd = box.script("import sys; sys.exit(3)")
    assert audit_command(cmd, "d.csv", "y", claim_exit=3, n=3).findings == 3
    crash = box.script("raise ValueError('x')", "c.py")
    with pytest.raises(ShamError, match="exit code 1"):
        audit_command(crash, "d.csv", "y", claim_exit=1, n=3)


def test_out_file(box):
    cmd = box.script("import sys,json; print('chatter'); json.dump({'hit': True}, open(sys.argv[2],'w'))") + ["{out}"]
    assert audit_command(cmd, "d.csv", "y", claim="hit", n=3).findings == 3


def test_awkward_csv_survives(box):
    text = '\ufeffnaïve;"a ""b""";y\r\n"x;1";"two\nlines";ä\r\nq;;b\r\nr;1.10;c\r\n'
    (box.path / "odd.csv").write_bytes(text.encode("utf-8"))
    cmd = box.script("import sys,json;b=open(sys.argv[1],'rb').read()\n"
                     "print(json.dumps({'b':b.decode('utf-8'),'hit':False}))")
    r = audit_command(cmd, "odd.csv", "y", claim="hit", n=3, sep=";")
    assert json.loads(r.real.__dict__["_text"])["b"] == text


@pytest.mark.parametrize("body,words", [
    ("", "empty"), ("x,y\n", "0 rows"), ("x,y\n1,2\n", "1 row"), ("x,y\n1,2\n3\n", "Row 3"),
    ("x,y\n1,2\n2,2\n", "single value"), ("x,y,y\n1,2,3\n1,3,4\n", "ambiguous"), ("x,z\n1,2\n1,3\n", "no column 'y'"),
])
def test_bad_files_are_explained(box, body, words):
    (box.path / "bad.csv").write_text(body)
    with pytest.raises(ShamError, match=words):
        audit_command(box.script(SUM), "bad.csv", "y", claim="hit", n=3)


def test_parquet(box):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    pd.DataFrame({"x": np.arange(40.0), "y": pd.Categorical(["a", "b"] * 20)}).to_parquet("d.parquet")
    # pyarrow 17 sometimes aborts while Python shuts down, so the script leaves without a shutdown
    cmd = box.script("import os,sys,json,pandas as pd;d=pd.read_parquet(sys.argv[1]);"
                     "print(json.dumps({'hit':str(d.y.dtype)=='category','y':''.join(d.y)}),flush=True);os._exit(0)")
    r = audit_command(cmd, "d.parquet", "y", claim="hit", n=3)
    assert r.findings == 3 and not r.warnings


def cli(capsys, *argv):
    code = main(list(argv))
    got = capsys.readouterr()
    return code, got.out, got.err


def test_cli_exit_codes_and_json(box, capsys):
    cmd = box.script(SUM)
    base = ["--data", "d.csv", "--target", "y", "-n", "80"]
    code, out, _ = cli(capsys, *base, "--claim", "hit", "--json", "--strict", "--", *cmd)
    got = json.loads(out)
    assert code == 0 and got["verdict"] == "ok" and got["false_findings"] == 0 and len(got["shams"]) == 80
    code, out, _ = cli(capsys, *base, "--claim", "r <= 1", "--", *cmd)
    assert code == 1 and "80 of 80" in out
    code, _, err = cli(capsys, *base, "--claim", "nope > 1", "--", *cmd)
    assert code == 2 and "no 'nope'" in err
    assert cli(capsys, *base, "--claim", "hit", "--", "python", "x.py")[0] == 2
    assert cli(capsys, *base, "--", *cmd)[0] == 2
    assert cli(capsys, *base, "--claim", "hit", "--", "no-such-program", "{data}")[0] == 2


def test_workers_overlap(box):
    cmd = box.script("import time,sys;time.sleep(1);print('{\"hit\": false}')")
    t = time.time()
    audit_command(cmd, "d.csv", "y", claim="hit", n=6, workers=6)
    assert time.time() - t < 6
    assert threading.active_count() < 10


def test_a_failed_run_is_tried_again(box):
    cmd = box.script("import pathlib,sys\nif not pathlib.Path('ready').exists(): sys.exit('service down')\n"
                     "print('{\"hit\": true}')")
    with pytest.raises(ShamError, match="service down"):
        audit_command(cmd, "d.csv", "y", claim="hit", n=2)
    (box.path / "ready").write_text("")
    assert audit_command(cmd, "d.csv", "y", claim="hit", n=2).findings == 2


def test_unicode_line_separators_stay_inside_their_cell(box):
    (box.path / "u.csv").write_text("x,y\na\u2028b,1\nc\x85d,2\ne\x0cf,3\n", encoding="utf-8")
    cmd = box.script("import sys,json;t=open(sys.argv[1],encoding='utf-8',newline='').read()\n"
                     "print(json.dumps({'hit': t.count('\\n') == 4 and 'a\\u2028b' in t}))")
    assert audit_command(cmd, "u.csv", "y", claim="hit", n=3).findings == 3


def test_a_program_that_is_not_python(box):
    import shutil
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    (box.path / "s.js").write_text("const t=require('fs').readFileSync(process.argv[2],'utf8');"
                                     "console.log(JSON.stringify({n:t.length}))")
    assert audit_command(["node", "s.js", "{data}"], "d.csv", "y", claim="n > 10", n=3).findings == 3
