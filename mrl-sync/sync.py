#!/usr/bin/env python3
"""LAB TUBE <- Madinah Regional Lab (MRL) catalogue sync.

Usage:
  python3 mrl-sync/sync.py MRL_TESTS_JSON [--apply]

MRL_TESTS_JSON is data/tests.json from github.com/mrltam/mrl-pulse.
Without --apply it only reports. With --apply it rewrites data.json.

What it keeps in step (idempotent, safe to run any time):
  * every MRL test/panel marked "add"/"panel" in decisions.json exists in
    data.json (matched by "mid") with MRL's specimen, tube and TAT;
  * allergen panels list their current allergens ("inc");
  * tests that MRL removed from its catalogue are removed here;
  * MRL entries with no decision yet are listed as UNDECIDED (exit code 3)
    so a person/Claude can decide: "add" (not done at MCH lab) or "dup".
Live availability (available / unavailable) is NOT stored here: the app
reads it straight from MRL every 2 minutes.
"""
import json, re, sys, datetime, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data.json")
DEC = os.path.join(ROOT, "mrl-sync", "decisions.json")
LOG = os.path.join(ROOT, "mrl-sync", "last-sync.json")
ORD = ["chem", "tdm", "horm", "hem", "imm", "ser", "bb", "flow", "mol", "cyto", "micro", "para", "histo"]

SP = {"SERUM": ("Serum", ["serum"]), "PLASMA": ("Plasma", ["plasma"]), "SERUM/PLASMA": ("Serum/plasma", ["serum", "plasma"]),
      "URINE": ("Urine", ["urine"]), "SWAB": ("Swab", ["swab"]), "CSF": ("CSF", ["csf"]), "SPUTUM": ("Sputum", ["sputum"]),
      "STOOL": ("Stool", ["stool"]), "BLOOD": ("Whole Blood", ["wb"]), "WHOLE BLOOD": ("Whole Blood", ["wb"])}
TB = {"RED": ("Red Top (Plain)", ["red"]), "PURPLE": ("Lavender/ Pink Top (EDTA Liquid)", ["lav"]), "EDTA": ("Lavender/ Pink Top (EDTA Liquid)", ["lav"]),
      "TRANSPORT MEDIA": ("VTM (Viral Transport Media)", ["vtm"]), "STERILE TUBE": ("Sterile Container", ["ster"]),
      "URINE CONTAINER": ("Urine container (non-sterile)", ["nonster"]), "PLAIN TUBE/ STERILE CONTAINER": ("Sterile Container", ["ster"]),
      "SLIDE": ("Glass slides", ["slide"])}


def tat(t):
    t = (t or "").strip().upper().replace("DAYS", " DAYS").replace("  ", " ")
    m = re.match(r"(\d+)\s*(DAY|HOUR|HR)", t)
    if not m:
        return (t.lower() or ""), None
    n = int(m.group(1))
    if m.group(2) == "DAY":
        return f"{n} {'day' if n == 1 else 'days'}", n * 24
    return f"{n} hours", n


def bucket(h):
    return "na" if h is None else "b4" if h <= 4 else "b24" if h <= 24 else "b72" if h <= 72 else "b7" if h <= 168 else "bx"


def fields(x):
    sp, sg = SP.get(x.get("sample_type", "").strip().upper(), (x.get("sample_type", "").title(), []))
    c, tb = TB.get(x.get("tube_color", "").strip().upper(), (x.get("tube_color", "").title(), ["other"]))
    if tb == ["vtm"] and sp == "Stool":
        c, tb = "Stool transport media", ["other"]
    t, h = tat(x.get("tat"))
    return {"sp": sp, "sg": sg, "c": c, "tb": tb, "t": t, "hr": h, "b": bucket(h)}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    apply = "--apply" in sys.argv
    M = json.load(open(sys.argv[1], encoding="utf-8"))
    data = json.load(open(DATA, encoding="utf-8"))
    dec = json.load(open(DEC, encoding="utf-8"))
    D = dec["decisions"]
    tests = data["tests"]
    today = datetime.date.today().isoformat()

    mrl = {x["id"]: x for x in M["tests"]}
    panels = {p["id"]: p for p in M.get("panels", [])}
    members = {}
    for x in M["tests"]:
        if x.get("panel_id"):
            members.setdefault(x["panel_id"], []).append(x["name"].strip())

    undecided = [x for x in M["tests"] if x["id"] not in D] + [p for p in M.get("panels", []) if p["id"] not in D]
    added, removed, updated = [], [], []

    # 1) remove tests MRL no longer lists
    keep = []
    for t in tests:
        mid = t.get("mid")
        if mid and mid not in mrl and mid not in panels:
            removed.append(t["n"])
            continue
        keep.append(t)
    tests = keep

    # 2) add / update decided entries
    by_mid = {t["mid"]: t for t in tests if t.get("mid")}
    nid = max([t["id"] for t in tests] + [-1]) + 1
    for mid, d in D.items():
        if d.get("a") not in ("add", "panel"):
            continue
        if d["a"] == "add":
            if mid not in mrl:
                continue
            f = fields(mrl[mid])
        else:
            if mid not in panels:
                continue
            first = next((x for x in M["tests"] if x.get("panel_id") == mid), {"sample_type": "SERUM", "tube_color": "RED", "tat": "7 DAYS"})
            f = fields(first)
            f["inc"] = members.get(mid, [])
        t = by_mid.get(mid)
        if t is None:
            rec = {"id": nid, "n": d["n"], "s": d.get("s", "imm"), **{k: f[k] for k in ("sp", "c")}, "v": "", "h": "", "t": f["t"], "st": "",
                   "rr": [], "sm": "", "so": True, "tb": f["tb"], "sg": f["sg"], "hr": f["hr"], "u": today, "b": f["b"], "dest": "mrl", "mid": mid}
            if "inc" in f:
                rec["inc"] = f["inc"]
            nid += 1
            # insert at the end of its section, keeping the section order
            sec_i = ORD.index(rec["s"]) if rec["s"] in ORD else len(ORD)
            pos = len(tests)
            for i, x in enumerate(tests):
                xi = ORD.index(x["s"]) if x["s"] in ORD else len(ORD)
                if xi > sec_i:
                    pos = i
                    break
            tests.insert(pos, rec)
            by_mid[mid] = rec
            added.append(rec["n"])
        else:
            ch = [k for k in ("sp", "sg", "c", "tb", "t", "hr", "b", "inc") if k in f and t.get(k) != f[k]]
            if ch:
                for k in ch:
                    t[k] = f[k]
                t["u"] = today
                t["dest"] = "mrl"
                t["so"] = True
                updated.append(f"{t['n']} ({', '.join(ch)})")

    report = {"date": today, "added": added, "removed": removed, "updated": updated,
              "undecided": [{"id": x["id"], "name": x["name"], "department": x.get("department_id"), "sample": x.get("sample_type"),
                             "tube": x.get("tube_color"), "tat": x.get("tat")} for x in undecided],
              "mrl_tests": len(M["tests"]), "lab_tube_tests": len(tests)}
    print(json.dumps(report, ensure_ascii=False, indent=1))

    if apply and (len(M["tests"]) < 200 or len(removed) > 15):
        print("SAFETY STOP: MRL catalogue looks incomplete or too many removals — nothing written.")
        sys.exit(4)
    if apply:
        if added or removed or updated:
            data["tests"] = tests
            if added or removed:
                cfg = data.setdefault("cfg", {})
                notes = [n for n in cfg.get("notes", []) if not str(n.get("id", "")).startswith("mrlsync")]
                parts = []
                if added:
                    parts.append("أُضيف: " + "، ".join(added[:8]) + (f" (+{len(added) - 8})" if len(added) > 8 else ""))
                if removed:
                    parts.append("أُزيل: " + "، ".join(removed[:8]) + (f" (+{len(removed) - 8})" if len(removed) > 8 else ""))
                exp = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
                notes.append({"id": "mrlsync" + today.replace("-", ""), "t": "🏛 تحديث تحاليل المختبر الإقليمي",
                              "m": " · ".join(parts), "k": "info", "at": today + " 08:00", "exp": exp})
                cfg["notes"] = notes
            with open(DATA, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        with open(LOG, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
    sys.exit(3 if undecided else 0)


if __name__ == "__main__":
    main()
