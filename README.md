# 月影の遺跡 — ver.1.3（PNG画像版）

ターン制探索アドベンチャー「月影の遺跡」のStreamlit版です。

## ver.1.3の更新内容

- マップ描画をSVG/HTML方式からPNG画像合成方式に変更
- Pillowで床・壁・プレイヤー・敵・結晶・出口などのPNG素材を合成
- `st.cache_resource` でPNG素材をキャッシュし、再描画時の読み込み負荷を軽減
- 小さなサンプルPNG素材を `assets/` に収録
- 既存のゲームルール、ターン制の進行、5階層構成は維持

## フォルダ構成

```text
tsukikage_ruins_v1_2_repository/
├── app.py
├── requirements.txt
├── README.md
└── assets/
    ├── floor.png
    ├── wall.png
    ├── crystal.png
    ├── door.png
    ├── player.png
    ├── slime.png
    ├── shadow_wolf.png
    ├── magic_orb.png
    ├── heart.png
    ├── potion.png
    ├── chest.png
    ├── portal.png
    └── sample_sprite_sheet.png
```

## 起動方法

```bash
pip install -r requirements.txt
streamlit run app.py
```

## PNG素材について

各ゲーム内スプライトは64×64ピクセルのPNGです。`sample_sprite_sheet.png` は素材の一覧見本です。
画像を差し替える場合は、同じファイル名・PNG形式で `assets/` に配置してください。
床と壁はタイル画像として使用し、その他の素材は透過PNGとして床の上に重ねて描画します。

## 動作確認

Python構文チェックとPNG素材の読み込み・マップ画像生成テストを実施しています。
Streamlitを実際のブラウザで操作するテストは、この生成環境では実施していません。


## ver.1.3 の変更点

- 移動・攻撃・防御・回復・新しい冒険の各ボタンを `on_click` コールバック方式に変更。
- ボタン操作によるゲーム状態の更新を、Streamlitの再描画より前に実行するようにしました。
- これにより、マップ画像はプレイヤーの行動と敵の行動が完了した後の状態で生成・表示されます。
- 画像素材は引き続き `assets/` 内のPNGを使用します。
