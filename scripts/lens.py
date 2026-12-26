#!/usr/bin/env python3
"""LENS MVP: local evidence store for leader-thinking distillation.
Original implementation adapted from the user-supplied LENS V1.2 design
(tested 2026-12-26), with fixes: GB18030 fallback decoding, speaker
allowlist for colon lines, relation enum, missing-record errors,
import skip reporting, evidence-pack export. Stdlib only, no network.
"""
import argparse, csv, hashlib, json, re, sqlite3, sys, unicodedata, uuid
from datetime import datetime, timezone
from pathlib import Path

NS = uuid.UUID("7b9e91d5-a03a-4f2b-92f4-9c5b8ad3f111")
KINDS = {"decision", "rule", "prediction", "audit"}
RELATIONS = {"supports", "contradicts", "derived_from", "audits", "predicts", "verifies", "supersedes"}
REQUIRED = {
    "decision": ["id", "leader_id", "title", "claim", "status", "created_at"],
    "rule": ["id", "leader_id", "statement", "status", "created_at", "supporting_evidence", "contradicting_evidence", "confidence"],
    "prediction": ["id", "leader_id", "prediction", "status", "created_at", "due_by", "basis_rule_ids", "basis_evidence_ids"],
    "audit": ["id", "leader_id", "target_id", "target_kind", "created_at", "review_level", "findings"],
}
ALIASES = {"speaker": ["speaker", "role", "author", "sender", "from"],
           "timestamp": ["timestamp", "time", "created_at", "date"],
           "text": ["text", "content", "message", "body"]}
TS_PATTERNS = [
    re.compile(r"^\[(?P<ts>\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?)\]\s*(?P<sp>[^:：]{1,30})[:：](?P<tx>.*)$"),
    re.compile(r"^(?P<ts>\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\s+(?P<sp>[^:：]{1,30})[:：](?P<tx>.*)$"),
    re.compile(r"^(?P<sp>[^:：]{1,30})\s+(?P<ts>\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2})[:：](?P<tx>.*)$"),
]
COLON = re.compile(r"^(?P<sp>[^:：]{1,30})[:：](?P<tx>.*)$")

def now(): return datetime.now(timezone.utc).isoformat()
def connect(db):
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); return c
def normalize(s): return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s)).strip()
def decode(data):
    for enc in ("utf-8-sig", "gb18030"):
        try: return data.decode(enc), enc
        except UnicodeDecodeError: continue
    raise ValueError("cannot decode as utf-8 or gb18030")

def init(db):
    c = connect(db)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS leaders(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,leader_id TEXT NOT NULL REFERENCES leaders(id),path TEXT NOT NULL,sha256 TEXT NOT NULL,encoding TEXT,created_at TEXT NOT NULL,UNIQUE(leader_id,sha256));
    CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,leader_id TEXT NOT NULL REFERENCES leaders(id),source_id TEXT NOT NULL REFERENCES sources(id),speaker TEXT,timestamp TEXT,raw_text TEXT NOT NULL,normalized_text TEXT NOT NULL,extraction_method TEXT NOT NULL,confidence REAL,locator_json TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,leader_id TEXT NOT NULL REFERENCES leaders(id),kind TEXT NOT NULL,payload_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS record_links(id INTEGER PRIMARY KEY AUTOINCREMENT,leader_id TEXT NOT NULL,from_kind TEXT NOT NULL,from_id TEXT NOT NULL,to_kind TEXT NOT NULL,to_id TEXT NOT NULL,relation TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(leader_id,from_kind,from_id,to_kind,to_id,relation));
    CREATE TABLE IF NOT EXISTS record_revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,leader_id TEXT NOT NULL,record_id TEXT NOT NULL,kind TEXT NOT NULL,old_json TEXT,new_json TEXT NOT NULL,changed_at TEXT NOT NULL);
    """)
    c.commit(); c.close()

def parse_text(text, filename, speakers):
    lines, out, i = text.splitlines(), [], 0
    def match_line(line):
        for p in TS_PATTERNS:
            m = p.match(line)
            if m: return m.groupdict()
        m = COLON.match(line)
        if m and speakers and m.group("sp").strip() in speakers:
            return {"sp": m.group("sp").strip(), "ts": None, "tx": m.group("tx")}
        return None
    while i < len(lines):
        if not lines[i].strip(): i += 1; continue
        start, g = i + 1, match_line(lines[i])
        if g:
            i += 1; cont = []
            while i < len(lines) and lines[i].strip() and not match_line(lines[i]):
                cont.append(lines[i]); i += 1
            raw = (g["tx"] or "") + ("\n" + "\n".join(cont) if cont else "")
            out.append({"raw_text": raw, "speaker": g["sp"].strip(), "timestamp": g.get("ts"),
                        "extraction_method": "text_parser", "confidence": 0.9,
                        "locator": {"file": filename, "line_start": start, "line_end": i, "message_index": len(out)}})
        else:
            out.append({"raw_text": lines[i], "speaker": None, "timestamp": None,
                        "extraction_method": "text_parser_unattributed", "confidence": 0.5,
                        "locator": {"file": filename, "line_start": start, "line_end": start, "message_index": len(out)}})
            i += 1
    return out

def from_obj(x, filename, index):
    if not isinstance(x, dict): x = {"text": str(x)}
    low = {str(k).lower(): v for k, v in x.items()}
    def pick(k):
        for a in ALIASES[k]:
            if a in low and low[a] is not None: return str(low[a])
        return None
    return {"raw_text": pick("text") or "", "speaker": pick("speaker"), "timestamp": pick("timestamp"),
            "extraction_method": "structured_parser", "confidence": 1.0,
            "locator": {"file": filename, "line_start": None, "line_end": None, "message_index": index}}

def parse_file(path, speakers):
    p, ext, data = Path(path), Path(path).suffix.lower(), Path(path).read_bytes()
    if ext in (".txt", ".md"):
        text, enc = decode(data); return data, enc, parse_text(text, str(p), speakers)
    if ext == ".json":
        text, enc = decode(data); obj = json.loads(text)
        items = obj.get("messages", obj.get("items", [obj])) if isinstance(obj, dict) else obj
        return data, enc, [from_obj(x, str(p), i) for i, x in enumerate(items)]
    if ext == ".jsonl":
        text, enc = decode(data)
        return data, enc, [from_obj(json.loads(x), str(p), i) for i, x in enumerate(text.splitlines()) if x.strip()]
    if ext == ".csv":
        text, enc = decode(data)
        return data, enc, [from_obj(x, str(p), i) for i, x in enumerate(csv.DictReader(text.splitlines()))]
    raise ValueError(f"unsupported file type: {ext}")

def do_import(db, lid, path, speakers):
    c = connect(db)
    if not c.execute("SELECT 1 FROM leaders WHERE id=?", (lid,)).fetchone():
        raise ValueError(f"unknown leader_id: {lid}")
    p = Path(path)
    files = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file())
    report = {"inserted": 0, "duplicate_sources": 0, "skipped": []}
    for f in files:
        try:
            data, enc, msgs = parse_file(f, speakers)
        except Exception as e:
            report["skipped"].append({"file": str(f), "reason": str(e)}); continue
        digest = hashlib.sha256(data).hexdigest()
        sid = str(uuid.uuid5(NS, f"{lid}:{digest}"))
        c.execute("INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?,?)", (sid, lid, str(f), digest, enc, now()))
        if c.execute("SELECT count(*) FROM evidence WHERE source_id=?", (sid,)).fetchone()[0] > 0:
            report["duplicate_sources"] += 1; continue
        srcdir = Path(db).parent / "sources"; srcdir.mkdir(parents=True, exist_ok=True)
        dest = srcdir / (digest + f.suffix.lower())
        if not dest.exists(): dest.write_bytes(data)
        for m in msgs:
            eid = str(uuid.uuid5(NS, f"{lid}:{sid}:{json.dumps(m['locator'], sort_keys=True)}"))
            c.execute("INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (eid, lid, sid, m["speaker"], m["timestamp"], m["raw_text"], normalize(m["raw_text"]),
                       m["extraction_method"], m["confidence"], json.dumps(m["locator"], ensure_ascii=False), now()))
            report["inserted"] += 1
    c.commit(); c.close(); return report

def search(db, lid, q, speaker=None, since=None, until=None, limit=20):
    c = connect(db)
    rows = c.execute("SELECT id,speaker,timestamp,raw_text,normalized_text,locator_json FROM evidence WHERE leader_id=?", (lid,)).fetchall()
    c.close()
    terms = [normalize(t).casefold() for t in q.split() if t]
    ranked = []
    for r in rows:
        if speaker and (r["speaker"] or "").casefold() != speaker.casefold(): continue
        ts = r["timestamp"] or ""
        if since and (not ts or ts[:10] < since): continue
        if until and (not ts or ts[:10] > until): continue
        hay = r["normalized_text"].casefold()
        if q and normalize(q).casefold() not in hay and not all(t in hay for t in terms): continue
        score = 100 if q and normalize(q).casefold() in hay else sum(10 for t in terms if t in hay)
        ranked.append((score, r))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return [{"id": r["id"], "speaker": r["speaker"], "timestamp": r["timestamp"], "raw_text": r["raw_text"],
             "locator": json.loads(r["locator_json"]), "score": s} for s, r in ranked[:limit]]

def validate(kind, obj):
    errs = [f"missing required field: {k}" for k in REQUIRED[kind] if k not in obj]
    if kind == "rule" and "confidence" in obj and not (isinstance(obj["confidence"], (int, float)) and 0 <= obj["confidence"] <= 1):
        errs.append("confidence must be a number in [0,1]")
    return errs

def record_get(c, lid, kind, rid):
    r = c.execute("SELECT payload_json FROM records WHERE leader_id=? AND kind=? AND id=?", (lid, kind, rid)).fetchone()
    return json.loads(r[0]) if r else None

def add_record(db, lid, kind, obj):
    if obj.get("leader_id") != lid: raise ValueError("leader_id mismatch")
    errs = validate(kind, obj)
    if errs: raise ValueError("; ".join(errs))
    c = connect(db)
    if not c.execute("SELECT 1 FROM leaders WHERE id=?", (lid,)).fetchone(): raise ValueError("unknown leader_id")
    c.execute("INSERT INTO records VALUES(?,?,?,?,?,?)", (obj["id"], lid, kind, json.dumps(obj, ensure_ascii=False), now(), now()))
    c.commit(); c.close()

def update_record(db, lid, kind, rid, obj):
    if obj.get("id") != rid or obj.get("leader_id") != lid: raise ValueError("id/leader_id mismatch")
    errs = validate(kind, obj)
    if errs: raise ValueError("; ".join(errs))
    c = connect(db); old = record_get(c, lid, kind, rid)
    if old is None: c.close(); raise ValueError(f"record not found: {kind}/{rid}")
    c.execute("UPDATE records SET payload_json=?,updated_at=? WHERE leader_id=? AND kind=? AND id=?",
              (json.dumps(obj, ensure_ascii=False), now(), lid, kind, rid))
    c.execute("INSERT INTO record_revisions(leader_id,record_id,kind,old_json,new_json,changed_at) VALUES(?,?,?,?,?,?)",
              (lid, rid, kind, json.dumps(old, ensure_ascii=False), json.dumps(obj, ensure_ascii=False), now()))
    c.commit(); c.close()

def main():
    ap = argparse.ArgumentParser(prog="lens")
    sub = ap.add_subparsers(dest="cmd", required=True)
    def dbarg(x): x.add_argument("--db", required=True)
    x = sub.add_parser("init"); dbarg(x)
    x = sub.add_parser("add-leader"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--name", required=True)
    x = sub.add_parser("import"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--path", required=True)
    x.add_argument("--speakers", default="", help="comma-separated known speaker names for colon-line parsing")
    x = sub.add_parser("search"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--q", default="")
    x.add_argument("--speaker"); x.add_argument("--since"); x.add_argument("--until"); x.add_argument("--limit", type=int, default=20)
    x = sub.add_parser("export"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--q", default=""); x.add_argument("--out", required=True); x.add_argument("--limit", type=int, default=30)
    for cmd in ("add-record", "update-record"):
        x = sub.add_parser(cmd); dbarg(x); x.add_argument("--leader-id", required=True)
        x.add_argument("--kind", choices=sorted(KINDS), required=True); x.add_argument("--json", required=True)
        if cmd == "update-record": x.add_argument("--id", required=True)
    x = sub.add_parser("get-record"); dbarg(x); x.add_argument("--leader-id", required=True)
    x.add_argument("--kind", choices=sorted(KINDS), required=True); x.add_argument("--id", required=True)
    x = sub.add_parser("list-records"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--kind", choices=sorted(KINDS), required=True)
    x = sub.add_parser("link"); dbarg(x); x.add_argument("--leader-id", required=True)
    for a in ("--from-kind", "--from-id", "--to-kind", "--to-id", "--relation"): x.add_argument(a, required=True)
    x = sub.add_parser("verify-prediction"); dbarg(x); x.add_argument("--leader-id", required=True); x.add_argument("--id", required=True)
    x.add_argument("--outcome", choices=["confirmed", "partially_confirmed", "disconfirmed", "expired"], required=True); x.add_argument("--notes", default="")
    x = sub.add_parser("stats"); dbarg(x); x.add_argument("--leader-id", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "init": init(a.db); print("initialized", a.db)
        elif a.cmd == "add-leader":
            c = connect(a.db); c.execute("INSERT INTO leaders VALUES(?,?,?)", (a.leader_id, a.name, now())); c.commit(); c.close()
            print("leader_added", a.leader_id)
        elif a.cmd == "import":
            speakers = {s.strip() for s in a.speakers.split(",") if s.strip()}
            print(json.dumps(do_import(a.db, a.leader_id, a.path, speakers), ensure_ascii=False, indent=2))
        elif a.cmd == "search":
            print(json.dumps(search(a.db, a.leader_id, a.q, a.speaker, a.since, a.until, a.limit), ensure_ascii=False, indent=2))
        elif a.cmd == "export":
            pack = {"leader_id": a.leader_id, "query": a.q, "generated_at": now(),
                    "evidence": search(a.db, a.leader_id, a.q, limit=a.limit)}
            Path(a.out).write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"exported {len(pack['evidence'])} evidence items to {a.out}")
        elif a.cmd in ("add-record", "update-record"):
            obj = json.loads(Path(a.json).read_text(encoding="utf-8"))
            if a.cmd == "add-record": add_record(a.db, a.leader_id, a.kind, obj); print("created", obj["id"])
            else: update_record(a.db, a.leader_id, a.kind, a.id, obj); print("updated", a.id)
        elif a.cmd == "get-record":
            c = connect(a.db); obj = record_get(c, a.leader_id, a.kind, a.id)
            if obj is None: c.close(); raise ValueError(f"record not found: {a.kind}/{a.id}")
            links = [dict(r) for r in c.execute(
                "SELECT from_kind,from_id,to_kind,to_id,relation FROM record_links WHERE leader_id=? AND ((from_kind=? AND from_id=?) OR (to_kind=? AND to_id=?))",
                (a.leader_id, a.kind, a.id, a.kind, a.id))]
            c.close(); print(json.dumps({"record": obj, "links": links}, ensure_ascii=False, indent=2))
        elif a.cmd == "list-records":
            c = connect(a.db)
            rows = c.execute("SELECT payload_json FROM records WHERE leader_id=? AND kind=? ORDER BY updated_at DESC", (a.leader_id, a.kind)).fetchall()
            c.close(); print(json.dumps([json.loads(r[0]) for r in rows], ensure_ascii=False, indent=2))
        elif a.cmd == "link":
            if a.relation not in RELATIONS: raise ValueError(f"relation must be one of {sorted(RELATIONS)}")
            c = connect(a.db)
            def exists(k, i):
                if k == "evidence": return c.execute("SELECT 1 FROM evidence WHERE leader_id=? AND id=?", (a.leader_id, i)).fetchone()
                if k in KINDS: return c.execute("SELECT 1 FROM records WHERE leader_id=? AND kind=? AND id=?", (a.leader_id, k, i)).fetchone()
                raise ValueError(f"unknown kind: {k}")
            if not exists(a.from_kind, a.from_id) or not exists(a.to_kind, a.to_id):
                c.close(); raise ValueError("link target missing or belongs to another leader")
            c.execute("INSERT OR IGNORE INTO record_links(leader_id,from_kind,from_id,to_kind,to_id,relation,created_at) VALUES(?,?,?,?,?,?,?)",
                      (a.leader_id, a.from_kind, a.from_id, a.to_kind, a.to_id, a.relation, now()))
            c.commit(); c.close(); print("linked")
        elif a.cmd == "verify-prediction":
            c = connect(a.db); obj = record_get(c, a.leader_id, "prediction", a.id); c.close()
            if not obj: raise ValueError(f"prediction not found: {a.id}")
            obj["status"] = a.outcome; obj["outcome_notes"] = a.notes; obj["verified_at"] = now()
            update_record(a.db, a.leader_id, "prediction", a.id, obj); print("verified", a.id)
        elif a.cmd == "stats":
            c = connect(a.db)
            out = {"evidence": c.execute("SELECT count(*) FROM evidence WHERE leader_id=?", (a.leader_id,)).fetchone()[0]}
            for k in sorted(KINDS):
                out[k] = c.execute("SELECT count(*) FROM records WHERE leader_id=? AND kind=?", (a.leader_id, k)).fetchone()[0]
            out["links"] = c.execute("SELECT count(*) FROM record_links WHERE leader_id=?", (a.leader_id,)).fetchone()[0]
            c.close(); print(json.dumps(out, ensure_ascii=False))
    except Exception as e:
        print("ERROR:", e, file=sys.stderr); sys.exit(2)

if __name__ == "__main__": main()
