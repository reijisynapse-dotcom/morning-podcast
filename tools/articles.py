"""観測ログ keywords/log/<日付>.json の articles (調査で開いた記事の一覧) を確認・出力する。
使い方:
  python3 tools/articles.py --check              形式を確認する
  python3 tools/articles.py [--days 14]          直近の記事を URL ごとに1件にまとめて JSON で出力する
--today YYYY-MM-DD で基準日を指定できる (省略時は日本時間の今日)。"""
import argparse, json, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGIONS = ["日本", "米国", "欧州", "アジア", "中東", "その他"]
USED = ["未使用", "短信", "主な話題"]   # 後ろほど番組での扱いが大きい

def problems(a, themes):
    if not isinstance(a, dict): return ["記事が辞書の形式ではない"]
    out = []
    text = lambda k: isinstance(a.get(k), str) and a[k].strip()
    for k in ("url", "title", "source", "summary"):
        if not text(k): out.append(f"{k} がない")
    if text("url") and not a["url"].startswith(("https://", "http://")): out.append("url が http で始まらない")
    if text("summary") and len(a["summary"]) > 200: out.append("summary が200字を超える")
    if a.get("theme") not in themes: out.append("theme がテーマ名と違う")
    if a.get("region") not in REGIONS: out.append(f"region は {'/'.join(REGIONS)} のいずれか")
    if a.get("used") not in USED: out.append(f"used は {'/'.join(USED)} のいずれか")
    terms = a.get("terms")
    if not isinstance(terms, list) or not all(isinstance(t, str) and t.strip() and "," not in t for t in terms):
        out.append("terms はカンマを含まない語の配列")
    if a.get("published") is not None:
        try: date.fromisoformat(a["published"])
        except (TypeError, ValueError): out.append("published は YYYY-MM-DD か null")
    return out

def collect(today, days):
    themes = json.loads((ROOT / "keywords.json").read_text(encoding="utf-8"))["themes"]
    merged, errors = {}, []
    for p in sorted((ROOT / "keywords/log").glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            day = date.fromisoformat(d["date"])
            items = d.get("articles", [])
            assert isinstance(items, list)
        except Exception as ex:
            errors.append(f"{p.name}: 読めない ({ex!r})"); continue
        if not 0 <= (today - day).days < days: continue
        for i, a in enumerate(items, 1):
            bad = problems(a, themes)
            if bad:
                errors.append(f"{p.name} の{i}件目: {'、'.join(bad)}"); continue
            row = {k: a[k] for k in ("url", "title", "source", "published", "theme", "terms", "region", "used", "summary") if k in a}
            row.setdefault("published", None)
            old = merged.get(row["url"])
            if old is None:
                merged[row["url"]] = {**row, "collected": d["date"]}
            elif USED.index(row["used"]) > USED.index(old["used"]):
                old["used"] = row["used"]
    return list(merged.values()), errors

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--today", type=date.fromisoformat,
                    default=datetime.now(timezone(timedelta(hours=9))).date())
    a = ap.parse_args()
    rows, errors = collect(a.today, a.days)
    for e in errors: print("形式エラー:", e, file=sys.stderr)
    if a.check: print(f"記事 {len(rows)} 件 / 形式エラー {len(errors)} 件")
    else: print(json.dumps(rows, ensure_ascii=False, indent=1))
    sys.exit(1 if errors else 0)

if __name__ == "__main__":
    main()
