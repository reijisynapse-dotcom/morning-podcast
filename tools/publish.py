"""episodes/*.json から docs/ (音声・RSS・一覧ページ) を作る。
使い方: sh tools/setup_voice.sh  (音声の取得。ffmpeg が必要) → python3 tools/publish.py
読みの確認: python3 tools/publish.py --yomi "確認したい文"
既にある MP3 は作り直さない。作り直すときは docs/audio/<日付>.mp3 を消す。
音声は最新の回から audio_keep_days 日分だけ配信する (GitHub Pages の容量上限対策)。古い回は参照記事だけ一覧に残す。"""
import glob, io, json, os, re, subprocess, sys, tempfile, html
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"; AUDIO = DOCS / "audio"
CFG = json.loads((ROOT / "tools/config.json").read_text())
READINGS = json.loads((ROOT / "tools/readings.json").read_text())
BASE = CFG["base_url"]
_voice = None
e = html.escape

def mmss(s): return f"{int(s)//60}:{int(s)%60:02d}"

def speakable(s):
    for a, b in READINGS: s = s.replace(a, b)
    return s.replace("「", "、").replace("」", "、")

def voice():
    global _voice
    if _voice is None:
        from voicevox_core.blocking import Onnxruntime, OpenJtalk, Synthesizer, VoiceModelFile
        d = os.environ.get("VOICE_DIR") or str(Path.home() / ".cache/morning-podcast-voice")
        ort = Onnxruntime.load_once(filename=glob.glob(d + "/ort/*/lib/libvoicevox_onnxruntime.so.*")[0])
        _voice = Synthesizer(ort, OpenJtalk(d + "/dict/open_jtalk_dic_utf_8-1.11"))
        with VoiceModelFile.open(d + "/" + CFG["voice"]["model"]) as m: _voice.load_voice_model(m)
    return _voice

def query(text):
    q = voice().create_audio_query(speakable(text), CFG["voice"]["style_id"])
    q.speed_scale = CFG["voice"]["speed"]
    return q

def synth(ep, out):
    import numpy as np, soundfile as sf
    parts, t, sr = [], 0.0, 24000
    def silence(sec):
        nonlocal t
        parts.append(np.zeros(int(sr * sec))); t += sec
    for ch in ep["chapters"]:
        ch["start"] = round(t, 2)
        for para in ch["script"]:
            for sent in re.findall(r"[^。]+。?", para):
                wav = voice().synthesis(query(sent), CFG["voice"]["style_id"])
                x, sr = sf.read(io.BytesIO(wav))
                parts.append(x); t += len(x) / sr
                silence(0.2)
            silence(0.4)
        silence(0.8)
    audio = np.concatenate(parts); audio = audio / np.abs(audio).max() * 0.95
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "a.wav"; sf.write(wav, audio, sr)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
            "-af", "loudnorm=I=-16:TP=-1.5", "-ac", "1", "-ar", "44100", "-b:a", "48k",
            "-metadata", "title=" + ep["title"], str(out)], check=True)
    ep["duration"] = round(t, 1)

def notes(ep):
    h = ["<p>参照記事</p>"]
    for c in ep["chapters"]:
        if not c["refs"]: continue
        h.append(f"<p>{mmss(c['start'])} {e(c['title'])}</p><ul>")
        h += [f'<li><a href="{e(u)}">{e(n)}</a></li>' for n, u in c["refs"]]
        h.append("</ul>")
    h.append(f"<p>{e(CFG['description'])}</p><p>{e(CFG['voice_credit'])}</p>")
    return "".join(h)

def cover():
    out = DOCS / "cover.jpg"
    if out.exists(): return
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (3000, 3000), (15, 76, 70)); d = ImageDraw.Draw(im)
    font = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    for text, size, y, color in [("建設・不動産DX", 330, 1150, (255, 255, 255)), ("朝刊", 760, 1800, (150, 224, 211))]:
        d.text((1500, y), text, font=ImageFont.truetype(font, size, index=0), fill=color, anchor="mm")
    im.save(out, quality=88)

def main():
    if sys.argv[1:2] == ["--yomi"]:
        for p in query(sys.argv[2]).accent_phrases: print("".join(m.text for m in p.moras), end=" ")
        print(); return
    AUDIO.mkdir(parents=True, exist_ok=True); cover(); (DOCS / ".nojekyll").touch()
    eps, archived = [], []
    paths = sorted((ROOT / "episodes").glob("*.json"), reverse=True)
    oldest = date.fromisoformat(paths[0].stem[:10]) - timedelta(days=CFG["audio_keep_days"] - 1)
    for path in paths:
        ep = json.loads(path.read_text()); ep["id"] = path.stem
        mp3 = AUDIO / f"{path.stem}.mp3"
        if date.fromisoformat(path.stem[:10]) < oldest:
            mp3.unlink(missing_ok=True); archived.append(ep); continue
        if not mp3.exists() or "duration" not in ep:
            synth(ep, mp3)
            path.write_text(json.dumps({k: v for k, v in ep.items() if k != "id"}, ensure_ascii=False, indent=1))
        ep["size"] = mp3.stat().st_size
        eps.append(ep)
    items = []
    for ep in eps:
        url = f"{BASE}audio/{ep['id']}.mp3"; n = notes(ep)
        items.append(f"""<item><title>{e(ep['title'])}</title><guid isPermaLink="false">{ep['id']}</guid>
<pubDate>{ep['pubdate']}</pubDate><link>{BASE}#d{ep['id']}</link>
<enclosure url="{url}" length="{ep['size']}" type="audio/mpeg"/>
<itunes:duration>{int(ep['duration'])}</itunes:duration><itunes:explicit>false</itunes:explicit>
<description><![CDATA[{n}]]></description><content:encoded><![CDATA[{n}]]></content:encoded></item>""")
    (DOCS / "feed.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>{e(CFG['show_title'])}</title><link>{BASE}</link><language>ja</language>
<description>{e(CFG['description'] + ' ' + CFG['voice_credit'])}</description>
<itunes:author>{e(CFG['author'])}</itunes:author><itunes:image href="{BASE}cover.jpg"/>
<itunes:category text="Technology"/><itunes:explicit>false</itunes:explicit><itunes:block>Yes</itunes:block>
{chr(10).join(items)}
</channel></rss>
""")
    blocks = "".join(f"""<section id="d{ep['id']}"><h2>{e(ep['title'])}</h2>
<audio controls preload="none" src="audio/{ep['id']}.mp3"></audio>{notes_short(ep)}</section>""" for ep in eps)
    blocks += "".join(f"""<section id="d{ep['id']}"><h2>{e(ep['title'])}</h2>{notes_short(ep)}</section>""" for ep in archived)
    (DOCS / "index.html").write_text(f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{e(CFG['show_title'])}</title><style>
:root{{color-scheme:light dark}}body{{max-width:680px;margin:0 auto;padding:20px 16px 48px;font:16px/1.75 -apple-system,"Hiragino Sans",sans-serif}}
h1{{font-size:22px}}h2{{font-size:17px}}h3{{font-size:15px;margin-bottom:0}}section{{border-top:1px solid #8886;padding:8px 0 16px}}audio{{width:100%}}
a{{overflow-wrap:anywhere}}small{{opacity:.75;display:block}}</style></head><body>
<h1>{e(CFG['show_title'])}</h1><p>{e(CFG['description'])}</p>
<p>ポッドキャストアプリに追加するURL:<br><a href="feed.xml">{BASE}feed.xml</a></p>
{blocks}<small>{e(CFG['voice_credit'])}</small></body></html>""")
    for ep in eps: print(ep["id"], mmss(ep["duration"]), f"{ep['size']/1e6:.1f}MB")
    print("episodes:", len(eps), "archived:", len(archived))

def notes_short(ep):
    return "".join(f"<h3>{mmss(c['start'])} {e(c['title'])}</h3><ul>" +
        "".join(f'<li><a href="{e(u)}">{e(n)}</a></li>' for n, u in c["refs"]) + "</ul>"
        for c in ep["chapters"] if c["refs"])

if __name__ == "__main__":
    main()
