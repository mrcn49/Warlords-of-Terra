"""Moduł zawierający logikę biznesową gry."""
import random

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.game_logic import (
    get_terrain_at, hex_distance, bot_turn,
    UNIT_STATS, COST_MAP
)
from app.models import Game, Player, HexEntity


def create_new_game(db: Session) -> int:
    """
    Inicjalizuje nową grę, czyści stare dane i tworzy jednostki startowe.

    Args:
        db (Session): Sesja bazy danych.

    Returns:
        int: ID nowo utworzonej gry.
    """
    try:
        db.query(HexEntity).delete()
        db.query(Player).delete()
        db.query(Game).delete()
        db.commit()
    except:
        db.rollback()

    map_seed = random.randint(1, 100000)
    game = Game(map_seed=map_seed)
    db.add(game)
    db.commit()

    p1 = Player(game_id=game.id, is_bot=False, gold=300)
    p2 = Player(game_id=game.id, is_bot=True, gold=300)
    db.add_all([p1, p2])
    db.commit()

    q1, r1 = -10, 5
    q2, r2 = 10, -5

    db.add(HexEntity(game_id=game.id, player_id=p1.id, unit_type="base", q=q1, r=r1, hp=400, max_hp=400, max_moves=1,
                     current_moves=1))
    db.add(HexEntity(game_id=game.id, player_id=p2.id, unit_type="base", q=q2, r=r2, hp=400, max_hp=400, max_moves=1,
                     current_moves=1))

    db.add(
        HexEntity(game_id=game.id, player_id=p1.id, unit_type="settler", q=q1 + 1, r=r1, hp=30, max_hp=30, max_moves=2,
                  current_moves=2))
    db.add(
        HexEntity(game_id=game.id, player_id=p2.id, unit_type="settler", q=q2 - 1, r=r2, hp=30, max_hp=30, max_moves=2,
                  current_moves=2))

    db.commit()
    return game.id


def execute_move(db: Session, game_id: int, unit_id: int, tq: int, tr: int):
    """
    Przetwarza ruch jednostki lub atak na wroga.

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): ID gry.
        unit_id (int): ID jednostki wykonującej akcję.
        tq (int): Współrzędna docelowa Q.
        tr (int): Współrzędna docelowa R.
    """
    game = db.query(Game).filter(Game.id == game_id).first()
    if game.winner_id: return

    unit = db.query(HexEntity).filter(HexEntity.id == unit_id).first()
    if not unit: raise HTTPException(404, f"Nie znaleziono jednostki {unit_id}")

    if unit.unit_type in ['tower', 'base']:
        raise HTTPException(400, "Budynki nie mogą się ruszać.")
    if unit.current_moves <= 0:
        raise HTTPException(400, "Brak punktów ruchu.")

    dist = hex_distance(unit.q, unit.r, tq, tr)
    stats = UNIT_STATS.get(unit.unit_type, UNIT_STATS["infantry"])

    target = db.query(HexEntity).filter_by(game_id=game_id, q=tq, r=tr).first()

    if target:
        if target.player_id == unit.player_id:
            raise HTTPException(400, "Pole zajęte przez sojusznika.")

        if dist > stats["range"]:
            raise HTTPException(400, f"Cel poza zasięgiem ({dist} > {stats['range']}).")

        target.hp -= stats["dmg"]
        unit.current_moves = 0

        if target.hp <= 0:
            if target.unit_type == 'base': game.winner_id = unit.player_id
            db.delete(target)
        else:
            t_stats = UNIT_STATS.get(target.unit_type, UNIT_STATS["infantry"])
            if dist <= t_stats["range"]:
                unit.hp -= int(t_stats["dmg"] * 0.75)
                if unit.hp <= 0: db.delete(unit)
    else:
        if dist > unit.current_moves:
            raise HTTPException(400, "Za daleko na ruch.")

        terrain = get_terrain_at(tq, tr, game.map_seed)
        if terrain == 'water':
            raise HTTPException(400, "Nie można wejść na wodę.")

        unit.q = tq
        unit.r = tr
        unit.current_moves -= dist

    db.commit()


def execute_base_attack(db: Session, game_id: int, base_id: int, target_id: int):
    """
    Przetwarza atak dystansowy bazy.

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): ID gry.
        base_id (int): ID bazy atakującej.
        target_id (int): ID jednostki celu.
    """
    game = db.query(Game).filter(Game.id == game_id).first()
    base = db.query(HexEntity).filter(HexEntity.id == base_id).first()
    target = db.query(HexEntity).filter(HexEntity.id == target_id).first()

    if not base: raise HTTPException(404, "Brak bazy.")
    if base.current_moves <= 0: raise HTTPException(400, "Baza już strzelała.")

    base_stats = UNIT_STATS["base"]
    dist = hex_distance(base.q, base.r, target.q, target.r)

    if dist > base_stats["range"]:
        raise HTTPException(400, "Cel poza zasięgiem bazy.")

    target.hp -= base_stats["dmg"]
    base.current_moves = 0

    if target.hp <= 0:
        if target.unit_type == 'base': game.winner_id = base.player_id
        db.delete(target)
    db.commit()


def execute_recruit(db: Session, game_id: int, unit_type: str, tq: int, tr: int):
    """
    Rekrutuje nową jednostkę, pobierając złoto i walidując pozycję.

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): ID gry.
        unit_type (str): Typ jednostki do zrekrutowania.
        tq (int): Współrzędna Q.
        tr (int): Współrzędna R.
    """
    game = db.query(Game).filter(Game.id == game_id).first()
    player = db.query(Player).filter(Player.game_id == game.id, Player.is_bot == False).first()

    cost = COST_MAP[unit_type]
    if player.gold < cost:
        raise HTTPException(400, f"Brak złota ({player.gold} < {cost}).")

    if db.query(HexEntity).filter_by(game_id=game.id, q=tq, r=tr).first():
        raise HTTPException(400, "Pole zajęte.")

    if get_terrain_at(tq, tr, game.map_seed) == 'water':
        raise HTTPException(400, "Woda.")

    base = db.query(HexEntity).filter_by(player_id=player.id, unit_type="base").first()
    if not base:
        raise HTTPException(400, "Brak bazy.")

    dist = hex_distance(base.q, base.r, tq, tr)
    if unit_type == 'tower':
        if dist > 4: raise HTTPException(400, "Wieża max 4 pola od bazy.")
    elif dist > 1:
        raise HTTPException(400, "Jednostki muszą być przy bazie.")

    player.gold -= cost
    s = UNIT_STATS[unit_type]
    db.add(HexEntity(
        game_id=game.id, player_id=player.id, unit_type=unit_type,
        q=tq, r=tr,
        hp=s["hp"], max_hp=s["hp"],
        max_moves=s["moves"], current_moves=0
    ))
    db.commit()


def process_end_turn(db: Session, game_id: int):
    """
    Obsługuje koniec tury: ataki wież, przychód i ruch bota.

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): ID gry.
    """
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game: raise HTTPException(404, "Gra nie istnieje.")

    towers = db.query(HexEntity).filter(HexEntity.game_id == game.id, HexEntity.unit_type == 'tower').all()
    tower_range = UNIT_STATS["tower"]["range"]
    tower_dmg = UNIT_STATS["tower"]["dmg"]

    for tower in towers:
        possible_targets = db.query(HexEntity).filter(
            HexEntity.game_id == game.id,
            HexEntity.player_id != tower.player_id
        ).all()

        valid = [t for t in possible_targets if hex_distance(tower.q, tower.r, t.q, t.r) <= tower_range]
        if valid:
            valid.sort(key=lambda t: hex_distance(tower.q, tower.r, t.q, t.r))
            target = valid[0]
            target.hp -= tower_dmg
            if target.hp <= 0:
                if target.unit_type == 'base': game.winner_id = tower.player_id
                db.delete(target)

    players = db.query(Player).filter(Player.game_id == game.id).all()
    for p in players:
        income = 10
        for u in p.entities:
            if u.unit_type == 'settler' and get_terrain_at(u.q, u.r, game.map_seed) == 'gold':
                income += 25
            u.current_moves = u.max_moves
        p.gold += income

    bot_turn(db, game)
    game.turn += 1
    db.commit()