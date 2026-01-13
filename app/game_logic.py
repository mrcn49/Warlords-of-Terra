import random
import heapq
from typing import List, Tuple, Set, Optional
from sqlalchemy.orm import Session
from app.models import HexEntity, Player, Game

MAP_RADIUS = 16

UNIT_STATS = {
    "settler": {"hp": 30, "moves": 2, "range": 1, "dmg": 1},
    "infantry": {"hp": 50, "moves": 2, "range": 2, "dmg": 20},
    "tank": {"hp": 120, "moves": 2, "range": 3, "dmg": 40},
    "tower": {"hp": 150, "moves": 0, "range": 4, "dmg": 30},
    "base": {"hp": 400, "moves": 0, "range": 5, "dmg": 50}
}
COST_MAP = {"settler": 150, "infantry": 100, "tank": 300, "tower": 1000}


def hex_distance(a_q: int, a_r: int, b_q: int, b_r: int) -> int:
    """
    Oblicza dystans na siatce heksagonalnej.

    Args:
        a_q (int): Współrzędna Q punktu A.
        a_r (int): Współrzędna R punktu A.
        b_q (int): Współrzędna Q punktu B.
        b_r (int): Współrzędna R punktu B.

    Returns:
        int: Liczba kroków między punktami.
    """
    return (abs(a_q - b_q) + abs(a_q + a_r - b_q - b_r) + abs(a_r - b_r)) // 2


def get_neighbors(q: int, r: int) -> List[Tuple[int, int]]:
    """
    Pobiera współrzędne sąsiadów danego heksa.

    Args:
        q (int): Współrzędna Q.
        r (int): Współrzędna R.

    Returns:
        List[Tuple[int, int]]: Lista krotek ze współrzędnymi 6 sąsiadów.
    """
    return [(q + 1, r), (q + 1, r - 1), (q, r - 1), (q - 1, r), (q - 1, r + 1), (q, r + 1)]


def get_terrain_at(q: int, r: int, seed: int) -> str:
    """
    Generuje typ terenu dla podanych współrzędnych.

    Args:
        q (int): Współrzędna Q.
        r (int): Współrzędna R.
        seed (int): Ziarno generatora losowego mapy.

    Returns:
        str: Nazwa typu terenu (np. 'water', 'gold').
    """
    rng = random.Random(seed + (q * 100) + r)
    if -3 <= q <= 3 and rng.random() < 0.35:
        return 'bridge' if rng.random() < 0.15 else 'water'
    if rng.random() < 0.14: return 'gold'
    if rng.random() < 0.18: return 'forest'
    return 'grass'


def get_full_map(seed: int) -> List[dict]:
    """
    Generuje dane całej mapy w zasięgu promienia.

    Args:
        seed (int): Ziarno generatora mapy.

    Returns:
        List[dict]: Lista słowników reprezentujących kafelki mapy.
    """
    tiles = []
    for q in range(-MAP_RADIUS, MAP_RADIUS + 1):
        for r in range(-MAP_RADIUS, MAP_RADIUS + 1):
            if hex_distance(0, 0, q, r) <= MAP_RADIUS:
                tiles.append({"q": q, "r": r, "type": get_terrain_at(q, r, seed)})
    return tiles


def resolve_combat(db: Session, attacker: HexEntity, target: HexEntity, game: Game) -> bool:
    """
    Obsługuje mechanikę walki, obrażeń i kontrataku.

    Args:
        db (Session): Sesja bazy danych.
        attacker (HexEntity): Jednostka atakująca.
        target (HexEntity): Jednostka broniąca się.
        game (Game): Obiekt gry.

    Returns:
        bool: True jeśli cel został zniszczony, False w przeciwnym razie.
    """
    att_stats = UNIT_STATS.get(attacker.unit_type, UNIT_STATS["infantry"])

    target.hp -= att_stats["dmg"]
    attacker.current_moves = 0

    if target.hp <= 0:
        if target.unit_type == 'base': game.winner_id = attacker.player_id
        db.delete(target)
        return True

    tar_stats = UNIT_STATS.get(target.unit_type, UNIT_STATS["infantry"])
    dist = hex_distance(attacker.q, attacker.r, target.q, target.r)

    if dist <= tar_stats["range"] and target.unit_type not in ['settler', 'base']:
        attacker.hp -= int(tar_stats["dmg"] * 0.75)
        if attacker.hp <= 0: db.delete(attacker)

    return False


def get_occupied_positions(db: Session, game_id: int) -> Set[Tuple[int, int]]:
    """
    Pobiera zbiór zajętych pól na mapie.

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): Identyfikator gry.

    Returns:
        Set[Tuple[int, int]]: Zbiór współrzędnych zajętych przez jednostki.
    """
    units = db.query(HexEntity).filter_by(game_id=game_id).all()
    return {(u.q, u.r) for u in units}


def find_nearest_gold(unit: HexEntity, db: Session, game: Game) -> Optional[Tuple[int, int]]:
    """
    Szuka najbliższego złoża złota wokół jednostki.

    Args:
        unit (HexEntity): Jednostka szukająca (zazwyczaj osadnik).
        db (Session): Sesja bazy danych.
        game (Game): Obiekt gry.

    Returns:
        Optional[Tuple[int, int]]: Współrzędne złota lub None.
    """
    best, min_d = None, 999
    for q in range(max(-16, unit.q - 10), min(17, unit.q + 10)):
        for r in range(max(-16, unit.r - 10), min(17, unit.r + 10)):
            if get_terrain_at(q, r, game.map_seed) == 'gold':
                occ = db.query(HexEntity).filter_by(game_id=game.id, q=q, r=r).first()
                if not occ or occ.id == unit.id:
                    d = hex_distance(unit.q, unit.r, q, r)
                    if d < min_d: min_d, best = d, (q, r)
    return best


def move_towards(game: Game, unit: HexEntity, tq: int, tr: int, occupied: Set[Tuple[int, int]]):
    """
    Przesuwa jednostkę o jeden krok w stronę celu używając A*.

    Args:
        game (Game): Obiekt gry.
        unit (HexEntity): Jednostka do przesunięcia.
        tq (int): Współrzędna Q celu.
        tr (int): Współrzędna R celu.
        occupied (Set[Tuple[int, int]]): Zbiór zajętych pól.

    Returns:
        None: Modyfikuje obiekt unit in-place.
    """
    if unit.q == tq and unit.r == tr: return

    frontier = [(0, (unit.q, unit.r))]
    came_from = {(unit.q, unit.r): None}
    cost_so_far = {(unit.q, unit.r): 0}

    target = (tq, tr)
    found = None

    while frontier:
        _, current = heapq.heappop(frontier)
        if current == target:
            found = current
            break
        if len(came_from) > 100: break

        for nq, nr in get_neighbors(*current):
            if hex_distance(0, 0, nq, nr) > MAP_RADIUS: continue
            if get_terrain_at(nq, nr, game.map_seed) == 'water': continue
            if (nq, nr) in occupied and (nq, nr) != target: continue

            new_cost = cost_so_far[current] + 1
            if (nq, nr) not in cost_so_far or new_cost < cost_so_far[(nq, nr)]:
                cost_so_far[(nq, nr)] = new_cost
                prio = new_cost + hex_distance(nq, nr, tq, tr)
                heapq.heappush(frontier, (prio, (nq, nr)))
                came_from[(nq, nr)] = current

    if not found:
        if not cost_so_far: return
        found = min(cost_so_far.keys(), key=lambda k: hex_distance(k[0], k[1], tq, tr))

    path = []
    curr = found
    while curr != (unit.q, unit.r):
        path.append(curr)
        curr = came_from.get(curr)
        if curr is None: return

    if path:
        next_step = path[-1]
        if next_step not in occupied:
            unit.q, unit.r = next_step
            unit.current_moves -= 1


def spawn_unit(db: Session, game: Game, player: Player, u_type: str, q: int, r: int):
    """
    Tworzy nową jednostkę i odejmuje złoto gracza.

    Args:
        db (Session): Sesja bazy danych.
        game (Game): Obiekt gry.
        player (Player): Właściciel jednostki.
        u_type (str): Typ jednostki.
        q (int): Współrzędna Q spawnu.
        r (int): Współrzędna R spawnu.

    Returns:
        None: Dodaje jednostkę do sesji DB.
    """
    s = UNIT_STATS[u_type]
    player.gold -= COST_MAP[u_type]
    db.add(HexEntity(
        game_id=game.id, player_id=player.id, unit_type=u_type,
        q=q, r=r, hp=s["hp"], max_hp=s["hp"], max_moves=s["moves"], current_moves=0
    ))


def bot_turn(db: Session, game: Game):
    """
    Wykonuje turę sztucznej inteligencji (rekrutacja i ruch).

    Args:
        db (Session): Sesja bazy danych.
        game (Game): Obiekt gry.

    Returns:
        None: Modyfikuje stan gry w bazie danych.
    """
    bot = db.query(Player).filter(Player.game_id == game.id, Player.is_bot == True).first()
    human = db.query(Player).filter(Player.game_id == game.id, Player.is_bot == False).first()
    if not bot or not human: return

    bot_base = db.query(HexEntity).filter_by(player_id=bot.id, unit_type="base").first()
    if not bot_base: return

    occupied = get_occupied_positions(db, game.id)
    human_units = human.entities

    army_score = sum(5 if u.unit_type == 'tank' else 2 for u in bot.entities if u.unit_type in ['tank', 'infantry'])
    enemy_score = sum(5 if u.unit_type == 'tank' else 2 for u in human.entities if u.unit_type in ['tank', 'infantry'])
    attack_mode = army_score > (enemy_score * 1.2) and army_score > 10

    settlers = [u for u in bot.entities if u.unit_type == 'settler']
    miners = [u for u in settlers if get_terrain_at(u.q, u.r, game.map_seed) == 'gold']

    spawn_q, spawn_r = None, None
    for nq, nr in get_neighbors(bot_base.q, bot_base.r):
        if get_terrain_at(nq, nr, game.map_seed) != 'water' and (nq, nr) not in occupied:
            spawn_q, spawn_r = nq, nr;
            break

    if spawn_q:
        u_type = None
        if len(miners) < 2 and len(settlers) < 4 and bot.gold >= 150:
            u_type = 'settler'
        elif bot.gold >= 1200:
            u_type = 'tower'
        elif bot.gold >= 300:
            u_type = 'tank'
        elif bot.gold >= 100:
            u_type = 'infantry'

        if u_type: spawn_unit(db, game, bot, u_type, spawn_q, spawn_r)

    human_base = db.query(HexEntity).filter_by(player_id=human.id, unit_type="base").first()
    target_base_pos = (human_base.q, human_base.r) if human_base else (0, 0)

    for unit in bot.entities:
        if unit.unit_type in ['base', 'tower'] or unit.current_moves <= 0: continue

        curr_occ = occupied.copy()
        if (unit.q, unit.r) in curr_occ: curr_occ.remove((unit.q, unit.r))

        if unit.unit_type == 'settler':
            if get_terrain_at(unit.q, unit.r, game.map_seed) == 'gold': continue
            gold_pos = find_nearest_gold(unit, db, game)
            if gold_pos:
                move_towards(game, unit, gold_pos[0], gold_pos[1], curr_occ)
                occupied.add((unit.q, unit.r))
            continue

        stats = UNIT_STATS.get(unit.unit_type, UNIT_STATS["infantry"])
        targets = [e for e in human_units if hex_distance(unit.q, unit.r, e.q, e.r) <= stats["range"]]

        if targets:
            targets.sort(key=lambda t: 0 if t.unit_type == 'base' else (2 if t.unit_type == 'tower' else 1))
            victim = targets[0]
            killed = resolve_combat(db, unit, victim, game)
            if killed and (victim.q, victim.r) in occupied: occupied.remove((victim.q, victim.r))
            continue

        if attack_mode:
            move_towards(game, unit, target_base_pos[0], target_base_pos[1], curr_occ)
        else:
            def_q = int(bot_base.q + (target_base_pos[0] - bot_base.q) * 0.3)
            def_r = int(bot_base.r + (target_base_pos[1] - bot_base.r) * 0.3)

            if hex_distance(unit.q, unit.r, def_q, def_r) > 3:
                move_towards(game, unit, def_q, def_r, curr_occ)
            else:
                neighs = get_neighbors(unit.q, unit.r)
                random.shuffle(neighs)
                for nq, nr in neighs:
                    if (nq, nr) not in curr_occ and get_terrain_at(nq, nr, game.map_seed) != 'water':
                        move_towards(game, unit, nq, nr, curr_occ);
                        break

        occupied.add((unit.q, unit.r))