from shamrun.cli import main


def test_demo_tells_the_two_scripts_apart(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["demo", "-n", "12"]) == 0
    out = capsys.readouterr().out
    leaky, fixed = out.split("fixed.py {data}")
    assert "12 of 12 still claimed" in leaky and "0 of 12 still claimed" in fixed
