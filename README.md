# 建設・不動産DX 朝刊

公開情報を要約した個人向けポッドキャストです。台本はAIが作成し、合成音声で読み上げます。

- 配信フィード: `docs/feed.xml`
- 台本と参照記事: `episodes/<日付>.json`
- 編集方針と毎日の手順: `EDITORIAL.md`
- 調査で確認した記事の一覧: `keywords/log/<日付>.json` の `articles`（`tools/articles.py` で確認・出力）
- 調査キーワード: `keywords.json`（観測ログは `keywords/log/`、毎週日曜に `tools/keywords.py` で見直し）
- 生成: `python3 tools/publish.py`（依存関係は同ファイルの冒頭を参照）
- GitHub Pages の公開元: `main` ブランチの `/docs`

## 音声

VOICEVOX:青山龍星

- ソフトウェア利用規約: https://voicevox.hiroshiba.jp/term/
- 音声モデル・音声ライブラリの規約: https://github.com/VOICEVOX/voicevox_vvm
- 生成に使うファイルはリポジトリに含めず、`tools/setup_voice.sh` で取得する
