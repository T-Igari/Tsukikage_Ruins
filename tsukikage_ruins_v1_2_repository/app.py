# -*- coding: utf-8 -*-
"""
月影の遺跡 — Streamlit turn-based adventure
起動: streamlit run app.py
必要: streamlit, pillow
"""
from __future__ import annotations

import random
from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw
import streamlit as st

# ---------------------------- Game constants ----------------------------
WIDTH = 9
HEIGHT = 9
STAGES = 5
CRYSTALS_PER_STAGE = 3
MAX_HP = 24
MAX_POTIONS = 3
DIRECTIONS = {"↑": (0, -1), "↓": (0, 1), "←": (-1, 0), "→": (1, 0)}
ENEMY_TYPES = {
    "スライム": {"hp": 5, "atk": 2, "range": 1, "glyph": "🟢", "score": 10},
    "影狼": {"hp": 7, "atk": 3, "range": 1, "glyph": "🐺", "score": 18},
    "魔導球": {"hp": 4, "atk": 2, "range": 3, "glyph": "🔮", "score": 22},
}

st.set_page_config(page_title="月影の遺跡", page_icon="🌙", layout="wide")


# ---------------------------- Utilities ----------------------------
def in_bounds(x, y):
    return 0 <= x < WIDTH and 0 <= y < HEIGHT


def neighbors(x, y):
    for dx, dy in DIRECTIONS.values():
        nx, ny = x + dx, y + dy
        if in_bounds(nx, ny):
            yield nx, ny


def connected_path(walls, start, goal):
    q = deque([start])
    seen = {start}
    while q:
        p = q.popleft()
        if p == goal:
            return True
        for n in neighbors(*p):
            if n not in walls and n not in seen:
                seen.add(n)
                q.append(n)
    return False


def make_stage(stage_num):
    """Generate a random board and ensure all objectives are reachable."""
    rng = random.Random(random.randrange(1, 10**9))
    start, exit_pos = (0, 0), (WIDTH - 1, HEIGHT - 1)
    all_cells = [(x, y) for y in range(HEIGHT) for x in range(WIDTH)]
    reserved = {start, exit_pos}
    # Keep a guaranteed corridor, then add random walls.
    corridor = {(x, 0) for x in range(WIDTH)} | {(WIDTH - 1, y) for y in range(HEIGHT)}
    candidates = [p for p in all_cells if p not in reserved and p not in corridor]
    wall_count = min(13 + stage_num * 2, len(candidates) // 2)
    walls = set(rng.sample(candidates, wall_count))
    while not connected_path(walls, start, exit_pos):
        walls.remove(rng.choice(tuple(walls)))

    available = [p for p in all_cells if p not in walls and p not in reserved]
    rng.shuffle(available)
    crystals = set(available[:CRYSTALS_PER_STAGE])
    available = [p for p in available if p not in crystals]

    enemy_count = min(3 + stage_num, 9)
    enemies = []
    for i in range(enemy_count):
        if not available:
            break
        pos = available.pop()
        kind = rng.choices(
            ["スライム", "影狼", "魔導球"],
            weights=[max(6 - stage_num, 1), 3 + stage_num, 1 + stage_num],
        )[0]
        data = ENEMY_TYPES[kind]
        enemies.append({
            "id": i, "kind": kind, "x": pos[0], "y": pos[1],
            "hp": data["hp"] + max(0, stage_num - 1),
            "max_hp": data["hp"] + max(0, stage_num - 1),
            "atk": data["atk"] + (stage_num - 1) // 2,
            "range": data["range"], "glyph": data["glyph"], "score": data["score"],
        })
    return {"walls": walls, "crystals": crystals, "exit": exit_pos, "enemies": enemies}


def new_game():
    return {
        "stage": 1, "hp": MAX_HP, "max_hp": MAX_HP, "potions": 2,
        "score": 0, "turn": 0, "kills": 0, "collected": 0,
        "stage_data": make_stage(1), "log": ["遺跡に足を踏み入れた。結晶を集め、出口を目指そう。"],
        "game_over": False, "won": False, "guard": False,
    }


def add_log(text):
    st.session_state.game["log"].append(text)
    st.session_state.game["log"] = st.session_state.game["log"][-7:]


def player_pos():
    return st.session_state.game["player"]


def start_game():
    st.session_state.game = new_game()
    st.session_state.game["player"] = (0, 0)


def enemy_at(x, y):
    for e in st.session_state.game["stage_data"]["enemies"]:
        if e["x"] == x and e["y"] == y:
            return e
    return None


def damage_enemy(enemy, damage):
    enemy["hp"] -= damage
    add_log(f"あなたの攻撃！ {enemy['kind']}に{damage}ダメージ。")
    if enemy["hp"] <= 0:
        add_log(f"{enemy['kind']}を倒した。")
        st.session_state.game["score"] += enemy["score"]
        st.session_state.game["kills"] += 1
        st.session_state.game["stage_data"]["enemies"].remove(enemy)


def enemies_turn():
    g = st.session_state.game
    if g["game_over"] or g["won"]:
        return
    px, py = g["player"]
    enemies = list(g["stage_data"]["enemies"])
    for e in enemies:
        if e not in g["stage_data"]["enemies"]:
            continue
        dx, dy = px - e["x"], py - e["y"]
        distance = abs(dx) + abs(dy)
        if distance <= e["range"] and (dx == 0 or dy == 0 or e["range"] == 1):
            damage = e["atk"]
            if g["guard"]:
                damage = max(1, (damage + 1) // 2)
            g["hp"] -= damage
            add_log(f"{e['kind']}の攻撃！ {damage}ダメージを受けた。")
        elif distance <= 7:
            # Move one step toward the player; avoid walls and occupied cells.
            occupied = {(other["x"], other["y"]) for other in g["stage_data"]["enemies"] if other["id"] != e["id"]}
            options = []
            for nx, ny in neighbors(e["x"], e["y"]):
                if (nx, ny) not in g["stage_data"]["walls"] and (nx, ny) not in occupied and (nx, ny) != (px, py):
                    options.append((abs(px - nx) + abs(py - ny), nx, ny))
            if options:
                _, e["x"], e["y"] = min(options)
    g["guard"] = False
    if g["hp"] <= 0:
        g["hp"] = 0
        g["game_over"] = True
        add_log("力尽きてしまった……。「新しい冒険」で再挑戦しよう。")


def finish_turn():
    g = st.session_state.game
    g["turn"] += 1
    enemies_turn()


def try_move(dx, dy):
    g = st.session_state.game
    if g["game_over"] or g["won"]:
        return
    x, y = g["player"]
    nx, ny = x + dx, y + dy
    if not in_bounds(nx, ny) or (nx, ny) in g["stage_data"]["walls"]:
        add_log("そこへは進めない。")
        return
    enemy = enemy_at(nx, ny)
    if enemy:
        damage_enemy(enemy, 4 + (g["stage"] // 2))
        finish_turn()
        return
    g["player"] = (nx, ny)
    if (nx, ny) in g["stage_data"]["crystals"]:
        g["stage_data"]["crystals"].remove((nx, ny))
        g["collected"] += 1
        g["score"] += 25
        add_log("月光の結晶を回収！ +25点")
    if (nx, ny) == g["stage_data"]["exit"]:
        if g["stage_data"]["crystals"]:
            add_log(f"出口は封印されている。残り結晶：{len(g['stage_data']['crystals'])}")
        else:
            if g["stage"] >= STAGES:
                g["won"] = True
                g["score"] += 100
                add_log("最深部を制覇！ 月影の遺跡を踏破した！")
            else:
                g["score"] += 50
                g["stage"] += 1
                g["stage_data"] = make_stage(g["stage"])
                g["player"] = (0, 0)
                g["hp"] = min(g["max_hp"], g["hp"] + 5)
                g["potions"] = min(MAX_POTIONS, g["potions"] + 1)
                add_log(f"第{g['stage'] - 1}層を突破！ 次の層へ進む。HPが少し回復した。")
                return
    finish_turn()


def attack():
    g = st.session_state.game
    if g["game_over"] or g["won"]:
        return
    x, y = g["player"]
    targets = [enemy_at(nx, ny) for nx, ny in neighbors(x, y)]
    targets = [e for e in targets if e]
    if not targets:
        add_log("攻撃できる敵が隣にいない。")
        return
    target = min(targets, key=lambda e: e["hp"])
    damage_enemy(target, 6 + g["stage"] // 2)
    finish_turn()


def guard():
    g = st.session_state.game
    if g["game_over"] or g["won"]:
        return
    g["guard"] = True
    add_log("身構えた。次の敵の攻撃を軽減する。")
    finish_turn()


def use_potion():
    g = st.session_state.game
    if g["game_over"] or g["won"]:
        return
    if g["potions"] <= 0:
        add_log("回復薬を持っていない。")
        return
    if g["hp"] >= g["max_hp"]:
        add_log("HPはすでに最大だ。")
        return
    g["potions"] -= 1
    heal = min(8, g["max_hp"] - g["hp"])
    g["hp"] += heal
    add_log(f"回復薬を使用。HPが{heal}回復した。")
    finish_turn()




@st.cache_resource
def load_assets():
    """Load small PNG sprite assets once and cache them for the session."""
    asset_dir = Path(__file__).parent / "assets"
    names = [
        "floor", "wall", "crystal", "door", "player", "slime",
        "shadow_wolf", "magic_orb", "potion", "heart", "chest", "portal",
    ]
    assets = {}
    for name in names:
        path = asset_dir / f"{name}.png"
        if not path.is_file():
            raise FileNotFoundError(f"PNG素材が見つかりません: {path}")
        assets[name] = Image.open(path).convert("RGBA")
    return assets


def render_map_png(game):
    """Compose the current dungeon map from PNG sprites with Pillow."""
    assets = load_assets()
    data = game["stage_data"]
    px, py = game["player"]
    cell, pad = 64, 12
    board = Image.new("RGBA", (WIDTH * cell + pad * 2, HEIGHT * cell + pad * 2), (16, 24, 39, 255))
    draw = ImageDraw.Draw(board, "RGBA")
    enemies = {(e["x"], e["y"]): e for e in data["enemies"]}

    for y in range(HEIGHT):
        for x in range(WIDTH):
            x0, y0 = pad + x * cell, pad + y * cell
            pos = (x, y)
            board.alpha_composite(assets["floor"], (x0, y0))
            if pos in data["walls"]:
                board.alpha_composite(assets["wall"], (x0, y0))
            elif pos in data["crystals"]:
                board.alpha_composite(assets["crystal"], (x0, y0))
            elif pos == data["exit"]:
                sprite = assets["chest"] if data["crystals"] else assets["door"]
                board.alpha_composite(sprite, (x0, y0))
            elif pos in enemies:
                enemy = enemies[pos]
                sprite_name = {
                    "スライム": "slime",
                    "影狼": "shadow_wolf",
                    "魔導球": "magic_orb",
                }.get(enemy["kind"], "slime")
                board.alpha_composite(assets[sprite_name], (x0, y0))
                ratio = max(0, enemy["hp"]) / max(1, enemy["max_hp"])
                draw.rounded_rectangle((x0 + 10, y0 + 55, x0 + 54, y0 + 60), radius=2, fill=(25, 31, 44, 230))
                draw.rounded_rectangle((x0 + 10, y0 + 55, x0 + 10 + int(44 * ratio), y0 + 60), radius=2, fill=(255, 105, 116, 255))

            # Fine cell separators improve readability without drawing SVG/HTML.
            draw.rounded_rectangle((x0 + 1, y0 + 1, x0 + 62, y0 + 62), radius=7, outline=(120, 145, 180, 95), width=1)

    # Draw the player last so the current position is always clearly visible.
    px0, py0 = pad + px * cell, pad + py * cell
    board.alpha_composite(assets["player"], (px0, py0))
    draw.rounded_rectangle((px0 + 2, py0 + 2, px0 + 61, py0 + 61), radius=8, outline=(190, 166, 255, 230), width=3)
    return board.convert("RGB")


# ---------------------------- UI ----------------------------
st.title("🌙 月影の遺跡")
st.caption("ターン制探索アドベンチャー · 5層の遺跡を踏破し、月光の結晶を集めよう · ver.1.2")

if "game" not in st.session_state:
    start_game()

g = st.session_state.game
if "player" not in g:
    g["player"] = (0, 0)

with st.sidebar:
    st.header("冒険者情報")
    st.metric("階層", f"{g['stage']} / {STAGES}")
    st.metric("スコア", g["score"])
    st.metric("撃破数", g["kills"])
    st.metric("ターン", g["turn"])
    hp_ratio = g["hp"] / g["max_hp"]
    st.progress(hp_ratio, text=f"HP {g['hp']} / {g['max_hp']}")
    st.write(f"🧪 回復薬：{g['potions']} / {MAX_POTIONS}")
    st.write(f"💎 残り結晶：{len(g['stage_data']['crystals'])}")
    st.divider()
    st.subheader("ルール")
    st.markdown(
        "- 移動：隣のマスへ進む\n"
        "- 敵のいるマスへ進むと攻撃\n"
        "- **攻撃**：隣接する敵に強攻撃\n"
        "- **防御**：次の敵攻撃を軽減\n"
        "- **回復**：回復薬でHPを回復\n"
        "- 結晶を全て集めると出口が開く\n"
        "- 全5層を突破するとクリア"
    )
    if st.button("🔄 新しい冒険", use_container_width=True):
        start_game()

left, right = st.columns([1.2, 1])
with left:
    st.subheader("遺跡マップ")
    data = g["stage_data"]
    st.image(render_map_png(g), use_container_width=True)
    st.caption("プレイヤー：冒険者　結晶：水色　出口：扉（結晶回収前は宝箱）　壁：石壁　敵：各種PNGスプライト")

with right:
    st.subheader("行動")
    st.write("移動したい方向を押してください。")
    _, up_col, _ = st.columns([1, 1, 1])
    with up_col:
        if st.button("⬆️ 上", use_container_width=True, disabled=g["game_over"] or g["won"]):
            try_move(0, -1)
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("⬅️ 左", use_container_width=True, disabled=g["game_over"] or g["won"]):
            try_move(-1, 0)
    with c2:
        if st.button("⬇️ 下", use_container_width=True, disabled=g["game_over"] or g["won"]):
            try_move(0, 1)
    with c3:
        if st.button("➡️ 右", use_container_width=True, disabled=g["game_over"] or g["won"]):
            try_move(1, 0)

    st.divider()
    a1, a2, a3 = st.columns(3)
    with a1:
        if st.button("⚔️ 攻撃", use_container_width=True, disabled=g["game_over"] or g["won"]):
            attack()
    with a2:
        if st.button("🛡️ 防御", use_container_width=True, disabled=g["game_over"] or g["won"]):
            guard()
    with a3:
        if st.button("🧪 回復", use_container_width=True, disabled=g["game_over"] or g["won"]):
            use_potion()

    st.divider()
    st.subheader("敵の状態")
    if data["enemies"]:
        for e in data["enemies"]:
            st.write(f"{e['glyph']} **{e['kind']}**　HP {e['hp']}/{e['max_hp']}")
    else:
        st.success("この階層の敵は全滅した！")

    if g["won"]:
        st.success(f"🏆 完全制覇！ 最終スコア：{g['score']}")
        st.balloons()
        if st.button("もう一度プレイ", type="primary"):
            start_game()
    elif g["game_over"]:
        st.error(f"冒険失敗…… スコア：{g['score']}")
        if st.button("再挑戦", type="primary"):
            start_game()

st.divider()
st.subheader("冒険ログ")
for entry in reversed(g["log"]):
    st.write("• " + entry)

st.caption("月影の遺跡 · シングルプレイ / ランダム生成マップ / 5層キャンペーン")
