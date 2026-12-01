#!/usr/bin/env python3
"""يبني «لوحة الإدخال والنشر» في <الموقع>/admin/ بعد بناء الموقع.

اللوحة صفحة ثابتة تعمل في المتصفح: تقرأ المواد من admin/entries.json (يكتبه هذا
السكربت من data/entries/ ومن القاعدة)، وتحفظ ما يُضاف أو يُعدَّل ملفًّا في
data/entries/ داخل المستودع عبر واجهة GitHub بمفتاح دخول صاحب الموقع. وكل حفظ
يشغّل نشر الموقع من جديد (.github/workflows/pages.yml).

التشغيل:  python3 scripts/build_admin.py --out _site
           python3 scripts/build_admin.py --out DIR --demo   (نسخة تجريبية لا تتصل بـ GitHub)
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "db" / "laqt.db"
SRC = ROOT / "admin-src"
ENTRIES = ROOT / "data" / "entries"
CONFIG = json.loads((ROOT / "scripts" / "site_config.json").read_text(encoding="utf-8"))


def repo_name() -> str:
    """owner/repo: من بيئة GitHub Actions، وإلا من عنوان origin."""
    if os.environ.get("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    try:
        url = subprocess.check_output(["git", "-C", str(ROOT), "remote", "get-url", "origin"], text=True).strip()
        m = re.search(r"github\.com[:/]([^/]+/[^/.]+)", url)
        if m:
            return m.group(1)
    except Exception:
        pass
    return CONFIG.get("repo", "")


NOTE_LINE = re.compile(r"^\(([٠-٩0-9]+)\) ?")


def split_irab(body):
    """نص الإعراب في القاعدة = المتن ثم «---» ثم الحواشي مرقمة (١) (٢)... فنفصلهما للتحرير."""
    text, _, rest = body.partition("\n---\n")
    notes = []
    for line in rest.split("\n") if rest else []:
        if NOTE_LINE.match(line) or not notes:
            notes.append(NOTE_LINE.sub("", line, count=1))
        else:
            notes[-1] += "\n" + line
    return text, notes


def export_imported(con, out_dir):
    """المواد المستوردة (المعنى الإجمالي والوقف والإعراب) ملفًّا لكل سورة في admin/imported/<sss>.json،
    بنصها الخام كما يُحرَّر، ومفتاحها الذي يُحفظ به تعديلها في data/edits/<المفتاح>.json."""
    edits_dir = ROOT / "data" / "edits"
    out_dir.mkdir(parents=True, exist_ok=True)
    by_surah, n = {}, 0
    rows = con.execute(
        "SELECT e.edit_key, e.kind, e.title, e.body, e.status, e.source_ref, s.title, a1.surah_id, a1.number, a2.number,"
        " ea.placement FROM entries e JOIN entry_ayat ea ON ea.entry_id = e.id AND ea.role = 'primary'"
        " JOIN ayat a1 ON a1.id = ea.first_ayah_id JOIN ayat a2 ON a2.id = ea.last_ayah_id"
        " LEFT JOIN sources s ON s.id = e.source_id WHERE e.edit_key IS NOT NULL ORDER BY e.id")
    for key, kind, title, body, status, ref, src, sura, a, b, place in rows:
        it = {"k": key, "kind": kind, "src": src, "a": a, "b": b}
        if kind == "irab":
            it["t"], it["n"] = split_irab(body)
        else:
            it["t"] = body
        if title:
            it["h"] = title
        if ref:
            it["ref"] = ref
        if place:
            it["p"] = place
        if status not in CONFIG.get("public_statuses", []):
            it["hid"] = 1
        if (edits_dir / f"{key}.json").exists():
            it["ed"] = 1
        by_surah.setdefault(sura, []).append(it)
        n += 1
    for sura, items in by_surah.items():
        (out_dir / f"{sura:03d}.json").write_text(
            json.dumps(items, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--demo", action="store_true", help="نسخة تجريبية تحفظ في المتصفح فقط")
    args = ap.parse_args()
    site = Path(args.out)
    out = site if args.demo else site / "admin"
    if out.exists() and not args.demo:
        shutil.rmtree(out)
    shutil.copytree(SRC, out, dirs_exist_ok=True)
    (out / "fonts").mkdir(exist_ok=True)
    shutil.copy(ROOT / "site-src" / "assets" / "fonts" / "hafs.18.woff2", out / "fonts" / "hafs.18.woff2")

    con = sqlite3.connect(DB)
    kinds = [{"id": k, "name": n} for k, n in con.execute("SELECT id, name_ar FROM content_kinds ORDER BY sort_order")]
    # الروابط كما بُنيت في القاعدة، ومنها الآيات المستشهد بها التي يكتشفها البناء تلقائيًا
    links = {}
    for eid, g1, g2, placement, role in con.execute(
            "SELECT entry_id, first_ayah_id, last_ayah_id, placement, role FROM entry_ayat"):
        links.setdefault(eid, []).append([g1, g2, role])
    imported = export_imported(con, out / "imported")
    con.close()

    entries = []
    for f in sorted(ENTRIES.glob("*.json")):
        e = json.loads(f.read_text(encoding="utf-8"))
        e["_links"] = links.get(e.get("id"), [])
        entries.append(e)

    if args.demo:
        shutil.copy(site / "assets" / "search-index.json", out / "search-index.json") \
            if (site / "assets" / "search-index.json").exists() else None
    cfg = {
        "repo": repo_name(),
        "branch": CONFIG.get("publish_branch", "main"),
        "entries_dir": "data/entries",
        "kinds": kinds,
        "hidden_kinds": CONFIG.get("hidden_kinds", []),
        "public_statuses": CONFIG.get("public_statuses", []),
        "index_url": "search-index.json" if args.demo else "../assets/search-index.json",
        "site_url": "" if args.demo else "../",
        "demo": args.demo,
        "suggest_url": (CONFIG.get("suggestions") or {}).get("supabase_url", "").rstrip("/"),
        "suggest_key": (CONFIG.get("suggestions") or {}).get("anon_key", ""),
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out / "config.js").write_text(
        "window.LAQT_ADMIN = " + json.dumps(cfg, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    (out / "entries.json").write_text(
        json.dumps({"built_at": cfg["built_at"], "entries": entries}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    print(f"اللوحة: {out}  ({len(entries)} مادة، و{imported} مادة مستوردة قابلة للتعديل، المستودع {cfg['repo'] or '؟'})")


if __name__ == "__main__":
    main()
