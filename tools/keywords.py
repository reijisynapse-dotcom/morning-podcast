"""調査キーワードの一覧と、追加・休止のルール。
使い方:
  python3 tools/keywords.py list                      毎日の調査で使う語と、観測中の候補
  python3 tools/keywords.py check                     見直し用: 追加できる候補、休止対象、偏り
  python3 tools/keywords.py apply --add "語=テーマ"    見直しを keywords.json に反映 (--add は0回以上)
--today YYYY-MM-DD で基準日を指定できる (省略時は日本時間の今日)。"""
import argparse, collections, json, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "keywords.json"
LOGS = ROOT / "keywords/log"
WINDOW = 28       # 候補を数える日数。追加した語がこの日数出てこなければ休止する
WEEKLY_MAX = 5    # 直近7日間に追加・再開できる語の上限
BANNED = ["AI政策", "AIガバナンス", "AIセキュリティ"]

def norm(s): return "".join(s.split()).lower()

def load():
    return json.loads(LIST.read_text(encoding="utf-8"))

def sightings(today):
    out = []
    for p in sorted(LOGS.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            day = date.fromisoformat(d["date"])
            for s in d["seen"]:
                row = {k: s[k].strip() for k in ("term", "theme", "source", "url")}
                if day <= today: out.append({**row, "date": day})
        except Exception as ex:
            sys.exit(f"観測ログの形式が違います: {p.name}: {ex!r}")
    return out

def recent(rows, today):
    return [r for r in rows if (today - r["date"]).days < WINDOW]

def eligible(rs):
    """別の日に、別の発信元で観測された組が1つでもあるか"""
    return any(a["date"] != b["date"] and norm(a["source"]) != norm(b["source"]) for a in rs for b in rs)

def by_term(rows):
    g = collections.defaultdict(list)
    for r in rows: g[norm(r["term"])].append(r)
    return g

def candidates(data, rows, today):
    """一覧にない語と休止中の語のうち、直近の観測があるもの"""
    active = {norm(k["term"]) for k in data["keywords"] if k["status"] == "active"}
    return {t: rs for t, rs in by_term(recent(rows, today)).items()
            if t not in active and not any(norm(b) in t for b in BANNED)}

def refresh(data, rows):
    g = by_term(rows)
    for k in data["keywords"]:
        days = [r["date"] for r in g.get(norm(k["term"]), [])]
        if k["last_seen"]: days.append(date.fromisoformat(k["last_seen"]))
        if days: k["last_seen"] = max(days).isoformat()

def to_pause(data, today):
    return [k for k in data["keywords"] if k["kind"] == "added" and k["status"] == "active"
            and (today - date.fromisoformat(k["last_seen"] or k["added"])).days >= WINDOW]

def used_this_week(data, today):
    return sum(1 for k in data["keywords"] if k["kind"] == "added" and not k.get("initial")
               and (today - date.fromisoformat(k["added"])).days < 7)

def cmd_list(data, rows, today):
    for theme in data["themes"]:
        terms = [k["term"] for k in data["keywords"] if k["theme"] == theme and k["status"] == "active"]
        print(f"{theme}: {'、'.join(terms)}")
    c = candidates(data, rows, today)
    if c:
        print("観測中の候補 (同じものを見つけたら、この表記で記録する):",
              "、".join(rs[-1]["term"] for rs in c.values()))
    for n in data["notes"]: print("申し送り:", n)

def cmd_check(data, rows, today):
    refresh(data, rows)
    print(f"基準日 {today} / 今週あと {max(0, WEEKLY_MAX - used_this_week(data, today))} 語まで追加できる")
    print("\n[追加できる候補]")
    for rs in candidates(data, rows, today).values():
        if not eligible(rs): continue
        print(f"- {rs[-1]['term']} ({rs[-1]['theme']})")
        for r in rs: print(f"    {r['date']} {r['source']} {r['url']}")
    print("\n[休止する語]")
    for k in to_pause(data, today): print(f"- {k['term']} (最後の観測: {k['last_seen'] or 'なし'})")
    week = [r for r in rows if (today - r["date"]).days < 7]
    print("\n[偏り: 直近7日の観測の発信元]")
    for s, n in collections.Counter(r["source"] for r in week).most_common(8): print(f"- {s}: {n}")
    print("\n[偏り: 直近7日の回の話題と参照先]")
    hosts = collections.Counter()
    for p in sorted((ROOT / "episodes").glob("*.json")):
        ep = json.loads(p.read_text(encoding="utf-8"))
        if not 0 <= (today - date.fromisoformat(ep["date"][:10])).days < 7: continue
        print(f"- {ep['title']}")
        hosts.update(urlparse(u).netloc for c in ep["chapters"] for _, u in c["refs"])
    print("参照先:", ", ".join(f"{h} {n}" for h, n in hosts.most_common(8)))

def cmd_apply(data, rows, today, adds):
    refresh(data, rows)
    c = candidates(data, rows, today)
    room = WEEKLY_MAX - used_this_week(data, today)
    if len(adds) > max(0, room):
        sys.exit(f"追加は直近7日で{WEEKLY_MAX}語まで。残り{max(0, room)}語です。何も変更していません。")
    done = set()
    for a in adds:
        term, sep, theme = (x.strip() for x in a.partition("="))
        t = norm(term)
        if not sep or theme not in data["themes"]:
            sys.exit(f"テーマ名が違います: {a} / 使えるテーマ: {'、'.join(data['themes'])}。何も変更していません。")
        if t in done or t not in c or not eligible(c[t]):
            sys.exit(f"追加の条件(別の日に別の発信元で2回以上)を満たしません: {term}。何も変更していません。")
        done.add(t)
        item = {"term": term, "theme": theme, "kind": "added", "added": today.isoformat(),
                "last_seen": max(r["date"] for r in c[t]).isoformat(), "status": "active"}
        old = [k for k in data["keywords"] if norm(k["term"]) == t]
        if old:
            old[0].update(item); old[0].pop("initial", None)
        else:
            data["keywords"].append(item)
        print("追加:", term)
    for k in to_pause(data, today):
        k["status"] = "paused"; print("休止:", k["term"])
    data["updated"] = today.isoformat()
    LIST.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["list", "check", "apply"])
    ap.add_argument("--add", action="append", default=[])
    ap.add_argument("--today", type=date.fromisoformat,
                    default=datetime.now(timezone(timedelta(hours=9))).date())
    a = ap.parse_args()
    data, rows = load(), sightings(a.today)
    if a.command == "list": cmd_list(data, rows, a.today)
    elif a.command == "check": cmd_check(data, rows, a.today)
    else: cmd_apply(data, rows, a.today, a.add)

if __name__ == "__main__":
    main()
