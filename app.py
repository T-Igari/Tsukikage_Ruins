# -*- coding: utf-8 -*-
"""
月影の遺跡 — Streamlit turn-based adventure
起動: streamlit run app.py
必要: streamlit, pillow
操作はon_clickコールバックで状態更新後に再描画する。
"""
from __future__ import annotations

import random
import math
from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw
import streamlit as st

# ---------------------------- Game constants ----------------------------
WIDTH = 9
HEIGHT = 9
STAGES = 5
CRYSTALS_PER_STAGE = 3
MAX_HP = 26
STAGE_NAMES = ["忘れられた回廊", "蒼月の水路", "影の獣道", "星詠みの祭壇", "月蝕の深殿"]
RELICS = {
    "月守りの護符": {"description": "最大HPが5増加し、取得時にHPを5回復。", "kind": "vitality", "icon": "🛡️"},
    "狩人の紋章": {"description": "攻撃力が増加。1個目は+2、2個目以降は各+1。", "kind": "power", "icon": "⚔️"},
    "星詠みの雫": {"description": "回復薬の回復量が5増加。", "kind": "healing", "icon": "💧"},
    "月影の共鳴石": {"description": "月光の結晶を拾うたびにHPを2回復。", "kind": "resonance", "icon": "💎"},
}
MAX_POTIONS = 3
DIRECTIONS = {"↑": (0, -1), "↓": (0, 1), "←": (-1, 0), "→": (1, 0)}
ENEMY_TYPES = {
    "スライム": {"hp": 5, "atk": 2, "range": 1, "glyph": "🟢", "score": 10},
    "影狼": {"hp": 7, "atk": 3, "range": 1, "glyph": "🐺", "score": 18},
    "魔導球": {"hp": 4, "atk": 2, "range": 3, "glyph": "🔮", "score": 22},
}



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
    """Generate a fully connected board with a safe starting area."""
    rng = random.Random(random.randrange(1, 10**9))
    start, exit_pos = (0, 0), (WIDTH - 1, HEIGHT - 1)
    all_cells = [(x, y) for y in range(HEIGHT) for x in range(WIDTH)]
    reserved = {start, exit_pos}
    corridor = {(x, 0) for x in range(WIDTH)} | {(WIDTH - 1, y) for y in range(HEIGHT)}
    candidates = [p for p in all_cells if p not in reserved and p not in corridor]
    wall_count = min(12 + stage_num * 2, len(candidates) // 2)

    def all_open_cells_connected(wall_set):
        open_cells = set(all_cells) - wall_set
        q, seen = deque([start]), {start}
        while q:
            for nxt in neighbors(*q.popleft()):
                if nxt in open_cells and nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        return seen == open_cells

    walls = set()
    for _ in range(120):
        candidate = set(rng.sample(candidates, wall_count))
        if all_open_cells_connected(candidate):
            walls = candidate
            break
    if not walls:
        walls = set(rng.sample(candidates, wall_count))
        while not all_open_cells_connected(walls) and walls:
            walls.remove(rng.choice(tuple(walls)))

    available = [p for p in all_cells if p not in walls and p not in reserved]
    rng.shuffle(available)
    crystals = set(available[:CRYSTALS_PER_STAGE])
    available = [p for p in available if p not in crystals]
    safe_spawn = [p for p in available if abs(p[0]) + abs(p[1]) >= 3]
    if len(safe_spawn) >= 2 + stage_num:
        available = safe_spawn
    rng.shuffle(available)

    enemy_count = min(2 + stage_num, 7)
    enemies = []
    for i in range(enemy_count):
        if not available:
            break
        pos = available.pop()
        kind = rng.choices(
            ["スライム", "影狼", "魔導球"],
            weights=[max(8 - stage_num, 3), 2 + stage_num, max(1, stage_num)],
        )[0]
        data = ENEMY_TYPES[kind]
        enemy_hp = data["hp"] + stage_num // 2
        enemy_atk = data["atk"] + (stage_num - 1) // 3
        enemies.append({
            "id": i, "kind": kind, "x": pos[0], "y": pos[1],
            "hp": enemy_hp, "max_hp": enemy_hp, "atk": enemy_atk,
            "range": data["range"], "glyph": data["glyph"], "score": data["score"],
        })
    return {"walls": walls, "crystals": crystals, "exit": exit_pos, "enemies": enemies}


def new_game():
    return {
        "stage": 1, "hp": MAX_HP, "max_hp": MAX_HP, "potions": 2,
        "score": 0, "turn": 0, "kills": 0, "collected": 0,
        "stage_data": make_stage(1), "log": ["遺跡に足を踏み入れた。結晶を集め、出口を目指そう。"],
        "game_over": False, "won": False, "guard": False,
        "relics": [], "awaiting_relic": False, "next_stage": None,
    }


def add_log(text):
    st.session_state.game["log"].append(text)
    st.session_state.game["log"] = st.session_state.game["log"][-7:]


def player_pos():
    return st.session_state.game["player"]


def start_game():
    st.session_state.game = new_game()
    st.session_state.game["player"] = (0, 0)


def damage_bonus():
    """The first Hunter emblem grants +2 damage; duplicates grant +1 each."""
    count = st.session_state.game["relics"].count("狩人の紋章")
    return 0 if count == 0 else count + 1


def choose_relic(name):
    g = st.session_state.game
    if not g.get("awaiting_relic") or name not in RELICS:
        return
    g["relics"].append(name)
    if name == "月守りの護符":
        g["max_hp"] += 5
        g["hp"] = min(g["max_hp"], g["hp"] + 5)
    add_log(f"遺物「{name}」を手に入れた。{RELICS[name]['description']}")
    g["stage"] = g["next_stage"]
    g["stage_data"] = make_stage(g["stage"])
    g["player"] = (0, 0)
    g["awaiting_relic"] = False
    g["next_stage"] = None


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


def enemy_next_step(enemy, player, occupied, walls):
    """Return the first step on a shortest walkable path toward the player."""
    origin = (enemy["x"], enemy["y"])
    queue, seen = deque([(origin, None)]), {origin}
    while queue:
        pos, first_step = queue.popleft()
        if pos == player:
            return first_step
        for nxt in neighbors(*pos):
            if nxt in seen or nxt in walls or (nxt in occupied and nxt != player):
                continue
            seen.add(nxt)
            queue.append((nxt, nxt if first_step is None else first_step))
    return None


def enemy_has_line_of_sight(enemy, player, walls):
    """Ranged attacks travel in straight corridors and cannot pass through walls."""
    ex, ey = enemy["x"], enemy["y"]
    px, py = player
    if ex != px and ey != py:
        return False
    if ex == px:
        step = 1 if py > ey else -1
        return all((ex, y) not in walls for y in range(ey + step, py, step))
    step = 1 if px > ex else -1
    return all((x, ey) not in walls for x in range(ex + step, px, step))


def enemy_action_for(enemy, player, enemies, walls):
    """Describe this enemy's next action against a stationary player."""
    dx, dy = player[0] - enemy["x"], player[1] - enemy["y"]
    distance = abs(dx) + abs(dy)
    can_attack = (
        distance <= enemy["range"]
        and (dx == 0 or dy == 0)
        and enemy_has_line_of_sight(enemy, player, walls)
    )
    if can_attack:
        return {"type": "attack", "damage": enemy["atk"]}
    if distance <= 12:
        occupied = {
            (other["x"], other["y"])
            for other in enemies if other["id"] != enemy["id"]
        }
        step = enemy_next_step(enemy, player, occupied, walls)
        if step:
            return {"type": "approach", "step": step}
    return {"type": "wait"}


def preview_enemy_actions(game):
    """Preview enemy actions in their actual turn order without changing the game."""
    player = tuple(game["player"])
    walls = game["stage_data"]["walls"]
    preview_enemies = [dict(enemy) for enemy in game["stage_data"]["enemies"]]
    plans = []
    for enemy in preview_enemies:
        action = enemy_action_for(enemy, player, preview_enemies, walls)
        plans.append({"id": enemy["id"], "kind": enemy["kind"], **action})
        if action["type"] == "approach":
            enemy["x"], enemy["y"] = action["step"]
    return plans


def enemies_turn():
    g = st.session_state.game
    if g["game_over"] or g["won"] or g.get("awaiting_relic"):
        return
    player = tuple(g["player"])
    walls = g["stage_data"]["walls"]
    enemies = g["stage_data"]["enemies"]
    for enemy in list(enemies):
        if enemy not in enemies:
            continue
        action = enemy_action_for(enemy, player, enemies, walls)
        if action["type"] == "attack":
            raw_damage = action["damage"]
            damage = max(1, (raw_damage + 1) // 2) if g["guard"] else raw_damage
            g["hp"] -= damage
            add_log(f"{enemy['kind']}の攻撃！ {damage}ダメージを受けた。")
            if g["guard"] and enemy in enemies:
                # A timely guard now has a small offensive payoff instead of only delaying defeat.
                enemy["hp"] -= 1
                add_log(f"防御で{enemy['kind']}に1ダメージを返した。")
                if enemy["hp"] <= 0:
                    add_log(f"反撃で{enemy['kind']}を倒した。")
                    g["score"] += enemy["score"]
                    g["kills"] += 1
                    enemies.remove(enemy)
            if g["hp"] <= 0:
                break
        elif action["type"] == "approach":
            enemy["x"], enemy["y"] = action["step"]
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
    if g["game_over"] or g["won"] or g.get("awaiting_relic"):
        return
    x, y = g["player"]
    nx, ny = x + dx, y + dy
    if not in_bounds(nx, ny) or (nx, ny) in g["stage_data"]["walls"]:
        add_log("そこへは進めない。")
        return
    enemy = enemy_at(nx, ny)
    if enemy:
        damage_enemy(enemy, 5 + (g["stage"] // 3) + damage_bonus())
        finish_turn()
        return
    g["player"] = (nx, ny)
    if (nx, ny) in g["stage_data"]["crystals"]:
        g["stage_data"]["crystals"].remove((nx, ny))
        g["collected"] += 1
        g["score"] += 25
        resonance = 2 * g["relics"].count("月影の共鳴石")
        healed = min(resonance, g["max_hp"] - g["hp"])
        g["hp"] += healed
        if healed:
            add_log(f"月光の結晶を回収！ +25点 / HPが{healed}回復")
        else:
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
                cleared = g["stage"]
                g["score"] += 50
                g["hp"] = min(g["max_hp"], g["hp"] + 5)
                g["potions"] = min(MAX_POTIONS, g["potions"] + 1)
                g["awaiting_relic"] = True
                g["next_stage"] = cleared + 1
                add_log(f"第{cleared}層を突破！ 遺物を選んで次の層へ進もう。")
                return
    finish_turn()


def attack():
    g = st.session_state.game
    if g["game_over"] or g["won"] or g.get("awaiting_relic"):
        return
    x, y = g["player"]
    targets = [enemy_at(nx, ny) for nx, ny in neighbors(x, y)]
    targets = [e for e in targets if e]
    if not targets:
        add_log("攻撃できる敵が隣にいない。")
        return
    target = min(targets, key=lambda e: e["hp"])
    damage_enemy(target, 7 + g["stage"] // 3 + damage_bonus())
    finish_turn()


def guard():
    g = st.session_state.game
    if g["game_over"] or g["won"] or g.get("awaiting_relic"):
        return
    g["guard"] = True
    add_log("反撃の構え！ このターンの被ダメージを半減し、攻撃してきた敵に1ダメージ返す。")
    finish_turn()


def use_potion():
    g = st.session_state.game
    if g["game_over"] or g["won"] or g.get("awaiting_relic"):
        return
    if g["potions"] <= 0:
        add_log("回復薬を持っていない。")
        return
    if g["hp"] >= g["max_hp"]:
        add_log("HPはすでに最大だ。")
        return
    g["potions"] -= 1
    heal_amount = 10 + 5 * g["relics"].count("星詠みの雫")
    heal = min(heal_amount, g["max_hp"] - g["hp"])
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


def draw_attack_indicator(draw, x0, y0):
    """Draw a high-contrast, large warning badge in the enemy cell."""
    box = (x0 + 37, y0 + 2, x0 + 62, y0 + 27)
    draw.ellipse((box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1), fill=(8, 12, 25, 255))
    draw.ellipse(box, fill=(198, 32, 53, 255), outline=(255, 255, 255, 255), width=2)
    # Draw the exclamation mark geometrically so it remains legible at small sizes.
    draw.rounded_rectangle((x0 + 48, y0 + 7, x0 + 52, y0 + 17), radius=2, fill=(255, 255, 255, 255))
    draw.ellipse((x0 + 48, y0 + 20, x0 + 52, y0 + 24), fill=(255, 255, 255, 255))


def draw_approach_indicator(draw, x0, y0, x, y, step):
    """Draw a large, unmistakable gold direction arrow on a dark badge.

    The old thin cyan line/triangle became a tiny glyph after the 600px map
    was scaled to the page.  This uses a filled arrow silhouette, a dark
    outline, and a contrasting badge so direction remains legible at phone size.
    """
    raw_dx = 0 if step[0] == x else (1 if step[0] > x else -1)
    raw_dy = 0 if step[1] == y else (1 if step[1] > y else -1)
    length = math.hypot(raw_dx, raw_dy)
    if length == 0:
        return
    dx, dy = raw_dx / length, raw_dy / length
    perp_x, perp_y = -dy, dx

    # 32px badge: large enough to survive map scaling, but small enough to
    # leave more of each enemy's face visible. It stays clear of the red badge.
    cx, cy = x0 + 17, y0 + 17
    draw.ellipse((x0 + 1, y0 + 1, x0 + 33, y0 + 33),
                 fill=(3, 8, 22, 255), outline=(255, 255, 255, 255), width=2)
    draw.ellipse((x0 + 3, y0 + 3, x0 + 31, y0 + 31),
                 fill=(7, 22, 43, 255), outline=(255, 190, 55, 255), width=3)

    # A single seven-point arrow polygon is easier to read than a thin shaft
    # and a separate small triangle. Coordinates are scaled for all directions.
    tip = (cx + dx * 11, cy + dy * 11)
    tail = (cx - dx * 10, cy - dy * 10)
    head_base = (tip[0] - dx * 7, tip[1] - dy * 7)
    points = [
        (tail[0] + perp_x * 3.5, tail[1] + perp_y * 3.5),
        (head_base[0] + perp_x * 3.5, head_base[1] + perp_y * 3.5),
        (head_base[0] + perp_x * 7.5, head_base[1] + perp_y * 7.5),
        tip,
        (head_base[0] - perp_x * 7.5, head_base[1] - perp_y * 7.5),
        (head_base[0] - perp_x * 3.5, head_base[1] - perp_y * 3.5),
        (tail[0] - perp_x * 3.5, tail[1] - perp_y * 3.5),
    ]
    closed = points + [points[0]]
    draw.line(closed, fill=(0, 0, 0, 255), width=9, joint="curve")
    draw.polygon(points, fill=(255, 224, 75, 255), outline=(255, 255, 245, 255), width=2)
    # A short dark center seam adds definition without fragmenting the arrow.
    seam_start = (cx - dx * 7, cy - dy * 7)
    seam_end = (cx + dx * 3, cy + dy * 3)
    draw.line((seam_start, seam_end), fill=(125, 75, 15, 255), width=1)


def render_map_png(game, assets=None):
    """Compose a layered dungeon map from PNG sprites with legible tactical overlays."""
    assets = assets or load_assets()
    data = game["stage_data"]
    px, py = game["player"]
    cell, pad = 32, 12
    board = Image.new("RGBA", (WIDTH * cell + pad * 2, HEIGHT * cell + pad * 2), (16, 24, 39, 255))
    draw = ImageDraw.Draw(board, "RGBA")
    enemies = {(e["x"], e["y"]): e for e in data["enemies"]}
    intents = {p["id"]: p for p in preview_enemy_actions(game)}
    crystal_badge = assets["crystal"].resize((22, 22), Image.Resampling.LANCZOS)

    for y in range(HEIGHT):
        for x in range(WIDTH):
            x0, y0 = pad + x * cell, pad + y * cell
            pos = (x, y)
            board.alpha_composite(assets["floor"], (x0, y0))
            if pos in data["walls"]:
                board.alpha_composite(assets["wall"], (x0, y0))
                # A distinct inset frame makes impassable tiles easier to scan.
                draw.rounded_rectangle((x0 + 2, y0 + 2, x0 + 61, y0 + 61), radius=7,
                                       outline=(177, 157, 213, 185), width=2)
            else:
                # Draw map objects in layers: a crystal must never hide an enemy.
                if pos in data["crystals"]:
                    board.alpha_composite(assets["crystal"], (x0, y0))
                if pos == data["exit"]:
                    sprite = assets["chest"] if data["crystals"] else assets["door"]
                    board.alpha_composite(sprite, (x0, y0))

                enemy = enemies.get(pos)
                if enemy:
                    sprite_name = {
                        "スライム": "slime",
                        "影狼": "shadow_wolf",
                        "魔導球": "magic_orb",
                    }.get(enemy["kind"], "slime")
                    board.alpha_composite(assets[sprite_name], (x0, y0))
                    intent = intents.get(enemy["id"], {"type": "wait"})
                    if intent["type"] == "attack":
                        draw_attack_indicator(draw, x0, y0)
                    elif intent["type"] == "approach":
                        draw_approach_indicator(draw, x0, y0, x, y, intent["step"])

                    # A small crystal marker remains visible when an enemy stands on it.
                    if pos in data["crystals"]:
                        draw.ellipse((x0 + 1, y0 + 31, x0 + 28, y0 + 58),
                                     fill=(8, 15, 31, 245), outline=(255, 223, 128, 255), width=2)
                        board.alpha_composite(crystal_badge, (x0 + 3, y0 + 33))

                    ratio = max(0, enemy["hp"]) / max(1, enemy["max_hp"])
                    # Thicker, outlined health bars remain visible when the map is scaled down.
                    draw.rounded_rectangle((x0 + 6, y0 + 55, x0 + 58, y0 + 62), radius=3,
                                           fill=(5, 8, 18, 255), outline=(235, 235, 255, 230), width=1)
                    fill_right = x0 + 7 + int(50 * ratio)
                    if fill_right > x0 + 7:
                        draw.rounded_rectangle((x0 + 7, y0 + 56, fill_right, y0 + 61), radius=2,
                                               fill=(255, 91, 111, 255))

            # Cell separators are slightly brighter to keep the 9x9 grid distinct on phones.
            draw.rounded_rectangle((x0 + 1, y0 + 1, x0 + 62, y0 + 62), radius=7,
                                   outline=(143, 165, 205, 135), width=1)

    # Draw the player last so the current position is always clear and unobscured.
    px0, py0 = pad + px * cell, pad + py * cell
    board.alpha_composite(assets["player"], (px0, py0))
    draw.rounded_rectangle((px0 + 1, py0 + 1, px0 + 62, py0 + 62), radius=9,
                           outline=(10, 12, 28, 255), width=5)
    draw.rounded_rectangle((px0 + 2, py0 + 2, px0 + 61, py0 + 61), radius=8,
                           outline=(210, 185, 255, 255), width=3)
    return board.convert("RGB")


# ---------------------------- UI ----------------------------
st.set_page_config(page_title="月影の遺跡", page_icon="🌙", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.5rem; padding-bottom: 2.5rem; max-width: 1440px;}
div[data-testid="stMetric"] {background: rgba(120,135,165,.08); padding: .65rem .8rem; border-radius: .8rem;}
div[data-testid="stButton"] button {min-height: 2.8rem; border-radius: .7rem; font-weight: 600;}
div[data-testid="stImage"] img {border-radius: 14px;}
.st-key-info_panel [role="radiogroup"] {display:flex; gap:.25rem; padding:.25rem; border-radius:.8rem; background:rgba(120,135,165,.12);}
.st-key-info_panel [role="radiogroup"] label {border:1px solid rgba(130,145,175,.28); border-radius:.65rem; padding:.35rem .55rem; background:rgba(255,255,255,.35);}
.st-key-info_panel [role="radiogroup"] label:has(input:checked) {border-color:rgba(116,139,205,.9); background:rgba(105,126,190,.2); font-weight:700;}
@media (max-width: 640px) {
 .block-container {padding-left: .8rem; padding-right: .8rem; padding-top: .8rem;}
 div[data-testid="stMetric"] {padding: .45rem .55rem;}
 div[data-testid="stButton"] button {min-height: 2.65rem; padding: .35rem .25rem;}
 h1 {font-size: 1.8rem !important;} h2 {font-size: 1.35rem !important;}
 .st-key-direction_controls [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: .35rem !important;}
 .st-key-direction_controls [data-testid="column"] {min-width: 0 !important; flex: 1 1 0 !important;}
 .st-key-info_panel [role="radiogroup"] {gap: .2rem !important; flex-wrap: nowrap !important;}
 .st-key-info_panel label {font-size: .82rem !important; padding:.3rem .4rem !important;}
}
</style>
""", unsafe_allow_html=True)

if "game" not in st.session_state:
    start_game()
g = st.session_state.game
if "player" not in g:
    g["player"] = (0, 0)

st.title("🌙 月影の遺跡")
st.caption("ターン制ローグライト・アドベンチャー · 敵の予告を読み、遺物を選びながら5層を踏破しよう · ver.1.9")
m1, m2, m3, m4 = st.columns(4)
m1.metric("階層", f"{g['stage']} / {STAGES}")
m2.metric("HP", f"{g['hp']} / {g['max_hp']}")
m3.metric("回復薬", f"{g['potions']} / {MAX_POTIONS}")
m4.metric("残り結晶", f"{len(g['stage_data']['crystals'])} / {CRYSTALS_PER_STAGE}")
st.progress(g["hp"] / g["max_hp"], text=f"体力 {g['hp']} / {g['max_hp']}")
st.markdown(f"**現在地：第{g['stage']}層「{STAGE_NAMES[g['stage'] - 1]}」**")
if g["relics"]:
    st.caption("所持遺物：" + " ・ ".join(g["relics"]))

with st.sidebar:
    st.header("冒険者情報")
    st.metric("スコア", g["score"])
    st.metric("撃破数", g["kills"])
    st.metric("ターン", g["turn"])
    st.divider()
    st.subheader("ルール")
    st.markdown(
        "- 移動：隣のマスへ進む。敵のいるマスへ進むと通常攻撃\n"
        "- **攻撃**：隣接する敵1体に強攻撃（HPが少ない敵を優先）\n"
        "- **防御**：このターンの被ダメージを半減し、攻撃してきた敵に1ダメージ返す\n"
        "- **回復**：回復薬を1個使い、HPを最大10回復（星詠みの雫で増加 / 敵も行動）\n"
        "- **結晶**：3個すべて集めると出口が開く\n"
        "- **階層突破**：次の階層へ進むとHPが5回復し、回復薬を1個補充\n"
        "- 全5層を突破するとクリア。壁越しに敵の遠距離攻撃は届かない\n"
        "- **遺物**：各階層突破時に4種類から1つ選び、冒険中ずっと効果が続く\n"
        "- **行動予告**：赤い「!」は現在位置に留まると攻撃される目安、金色の矢印は敵の接近方向"
    )
    st.button("🔄 新しい冒険", use_container_width=True, on_click=start_game)

left, right = st.columns([1.15, 1], gap="large")
with left:
    st.subheader("遺跡マップ")
    data = g["stage_data"]
    st.image(render_map_png(g), use_container_width=True)
    st.caption("冒険者：紫枠　結晶：青い結晶　出口：宝箱（封印）/扉（解放）　壁：紫の内枠")
    st.caption("敵HP：赤いバー　赤い丸の !：攻撃予告　金色の矢印：接近予告　敵の下に結晶バッジがあれば同じマスに結晶があります")

with right:
    active = not (g["game_over"] or g["won"] or g.get("awaiting_relic"))
    if g.get("awaiting_relic"):
        st.subheader("✨ 遺物を選択")
        st.write("遺跡の奥で古代の遺物を発見した。次の階層へ進む前に、1つ選ぼう。")
        for relic_name, relic in RELICS.items():
            owned = g["relics"].count(relic_name)
            st.button(
                f"{relic['icon']} {relic_name}" + (f"（所持 {owned}）" if owned else ""),
                key=f"relic_{relic_name}", use_container_width=True,
                help=relic["description"], on_click=choose_relic, args=(relic_name,)
            )
            st.caption(relic["description"])
        st.info("遺物を選ぶまで敵は行動せず、ターンも進みません。")
    st.subheader("行動")
    plans = preview_enemy_actions(g) if active else []
    attacking = [p for p in plans if p["type"] == "attack"]
    incoming = sum(p["damage"] for p in attacking)
    # A keyed horizontal selector behaves like a sliding tab strip and survives turn reruns.
    panel = st.radio(
        "情報パネル", ["行動予告", "敵の状態", "冒険ログ"],
        horizontal=True, key="info_panel", label_visibility="collapsed",
    )
    if panel == "行動予告":
        st.markdown(f"**攻撃予告：{len(attacking)}体 / 想定ダメージ：{incoming}**")
        st.caption("現在の位置に留まった場合の予測です。移動すると敵の行動も変わります。")
        if not active:
            st.caption("現在は行動できません。")
        elif not plans:
            st.caption("現在、行動する敵はいません。")
        for plan in plans:
            if plan["type"] == "attack":
                st.write(f"🔴 **{plan['kind']}**：攻撃（{plan['damage']}ダメージ）")
            elif plan["type"] == "approach":
                st.write(f"🔵 **{plan['kind']}**：接近（次の位置 {plan['step'][0] + 1}, {plan['step'][1] + 1}）")
            else:
                st.write(f"· **{plan['kind']}**：待機")
    elif panel == "敵の状態":
        if data["enemies"]:
            for enemy in data["enemies"]:
                st.write(f"{enemy['glyph']} **{enemy['kind']}**　HP {enemy['hp']}/{enemy['max_hp']}")
                st.progress(enemy["hp"] / enemy["max_hp"])
        else:
            st.success("この階層の敵は全滅した！")
    else:
        for entry in reversed(g["log"]):
            st.write("• " + entry)

    st.caption("行動を選ぶと敵も行動し、ターンが進みます。")
    with st.container(key="direction_controls"):
        # Familiar four-way D-pad: up, left/right, down, with an empty center.
        top = st.columns(3, gap="small")
        top[1].button("⬆️", key="move_up", use_container_width=True,
                      disabled=not active, on_click=try_move, args=(0, -1))
        middle = st.columns(3, gap="small")
        middle[0].button("⬅️", key="move_left", use_container_width=True,
                         disabled=not active, on_click=try_move, args=(-1, 0))
        middle[2].button("➡️", key="move_right", use_container_width=True,
                         disabled=not active, on_click=try_move, args=(1, 0))
        bottom = st.columns(3, gap="small")
        bottom[1].button("⬇️", key="move_down", use_container_width=True,
                         disabled=not active, on_click=try_move, args=(0, 1))
    st.divider()
    a1, a2, a3 = st.columns(3, gap="small")
    with a1:
        st.button("⚔️ 攻撃", use_container_width=True, disabled=not active, on_click=attack)
    with a2:
        st.button("🛡️ 防御", use_container_width=True, disabled=not active, on_click=guard)
    with a3:
        st.button("🧪 回復", use_container_width=True, disabled=not active, on_click=use_potion)

if g["won"]:
    st.success(f"🏆 完全制覇！ 最終スコア：{g['score']}")
    st.balloons()
    st.button("もう一度プレイ", type="primary", on_click=start_game)
elif g["game_over"]:
    st.error(f"冒険失敗…… スコア：{g['score']}")
    st.button("再挑戦", type="primary", on_click=start_game)

st.caption("月影の遺跡 · シングルプレイ / ランダム生成マップ / 敵行動予告 / 遺物収集型5層キャンペーン · ver.1.9")
