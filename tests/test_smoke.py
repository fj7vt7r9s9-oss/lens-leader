import json, pathlib, subprocess, sys, tempfile
BASE = pathlib.Path(__file__).resolve().parents[1]
CLI = BASE / "scripts" / "lens.py"
def run(*args):
    return subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)
def main():
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td); db = td / "lens.sqlite3"
        assert run("init", "--db", db).returncode == 0
        assert run("add-leader", "--db", db, "--leader-id", "L-1", "--name", "领导A").returncode == 0
        assert run("add-leader", "--db", db, "--leader-id", "L-1", "--name", "重复").returncode != 0
        inbox = td / "inbox"; inbox.mkdir()
        (inbox / "chat.txt").write_text("[2026-12-20 10:20:00] 领导A:  项目延期了，先缩范围  \n\n结论：预算不能超\n", encoding="utf-8")
        (inbox / "gbk.txt").write_bytes("领导A：预算审批".encode("gbk"))
        r = run("import", "--db", db, "--leader-id", "L-1", "--path", inbox, "--speakers", "领导A,我")
        assert r.returncode == 0, r.stderr
        s = run("search", "--db", db, "--leader-id", "L-1", "--q", "预算")
        assert s.returncode == 0 and "预算" in s.stdout and '"speaker": "结论"' not in s.stdout
        rule = {"id": "R-000001", "leader_id": "L-1", "statement": "延期时倾向缩范围", "status": "candidate",
                "created_at": "2026-12-26T00:00:00Z", "supporting_evidence": [], "contradicting_evidence": [],
                "scope": [], "confidence": 0.4, "last_verified_at": None}
        f = td / "rule.json"; f.write_text(json.dumps(rule, ensure_ascii=False), encoding="utf-8")
        assert run("add-record", "--db", db, "--leader-id", "L-1", "--kind", "rule", "--json", f).returncode == 0
        assert "R-000001" in run("get-record", "--db", db, "--leader-id", "L-1", "--kind", "rule", "--id", "R-000001").stdout
        assert run("get-record", "--db", db, "--leader-id", "L-1", "--kind", "rule", "--id", "R-NOPE").returncode != 0
    print("ALL SMOKE TESTS PASSED")
if __name__ == "__main__":
    main()
