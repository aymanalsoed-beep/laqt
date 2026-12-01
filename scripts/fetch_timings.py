#!/usr/bin/env python3
"""يجلب توقيتات الآيات للتلاوات المسجلة سورةً كاملة (mode=surah) من واجهة mp3quran،
ويحفظها مختصرة في <out>/assets/timings/<read>/<sss>.json بصيغة [[بداية، نهاية] لكل آية بالمللي ثانية]،
والعنصر 0 للاستعاذة/البسملة قبل الآية الأولى. يُشغَّل في مسار النشر؛ والفشل لا يوقف البناء
(الواجهة تجرب الواجهة مباشرة عند غياب الملف)."""
import json, sys, time, urllib.request
from pathlib import Path

API = "https://www.mp3quran.net/api/v3/ayat_timing?surah={s}&read={r}"
CONFIG = json.loads((Path(__file__).parent / "site_config.json").read_text(encoding="utf-8"))


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "laqt-build"}), timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(2 * (i + 1))
    raise err


def main():
    out = Path(sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "_site")
    failed = 0
    for rec in CONFIG["audio"]["reciters"]:
        read = rec.get("timing_read")
        if rec.get("mode") != "surah" or not read:
            continue
        d = out / "assets" / "timings" / str(read)
        d.mkdir(parents=True, exist_ok=True)
        for s in range(1, 115):
            f = d / f"{s:03d}.json"
            if f.exists():
                continue
            try:
                rows = get(API.format(s=s, r=read))
                n = max(x["ayah"] for x in rows)
                arr = [None] * (n + 1)
                for x in rows:
                    arr[x["ayah"]] = [x["start_time"], x["end_time"]]
                f.write_text(json.dumps(arr, separators=(",", ":")), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                failed += 1
                print(f"تعذّر جلب توقيت السورة {s} للقراءة {read}: {e}", file=sys.stderr)
    print(f"التوقيتات: تمت، والإخفاقات {failed}")


if __name__ == "__main__":
    main()
