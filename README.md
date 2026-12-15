# 月影の遺跡 ver.1.1

## ファイル構成
- `app.py` — Streamlitゲーム本体。各ターンのマップSVGを生成します。
- `assets/map_assets.svg` — マップの共通グラデーション・フィルター定義。
- `requirements.txt` — Python依存ライブラリ。

## 起動方法
```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

`app.py` と `assets` フォルダは同じリポジトリ内に配置してください。
