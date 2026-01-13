"""Moduł zawierający funkcje pomocnicze do przetwarzania danych."""
from sqlalchemy.orm import Session
from app.models import Game, Player, HexEntity
from app.schemas import GameState, UnitSchema
from app.game_logic import get_full_map


def build_response(db: Session, game_id: int) -> GameState:
    """
    Buduje kompletny obiekt stanu gry na podstawie danych z bazy.

    Funkcja pobiera informacje o grze, graczach i jednostkach,
    a następnie konwertuje je na format zgodny ze schematem API.
    Generuje również mapę na podstawie ziarna (seed).

    Args:
        db (Session): Sesja bazy danych.
        game_id (int): Identyfikator gry.

    Returns:
        GameState: Obiekt stanu gry gotowy do zwrócenia przez API.
                   Zwraca None, jeśli gra nie istnieje.
    """
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game: return None

    p1 = db.query(Player).filter(Player.game_id == game.id, Player.is_bot == False).first()
    p2 = db.query(Player).filter(Player.game_id == game.id, Player.is_bot == True).first()
    units = db.query(HexEntity).filter(HexEntity.game_id == game.id).all()

    unit_list = [
        UnitSchema(
            id=u.id, player_id=u.player_id, unit_type=u.unit_type,
            q=u.q, r=u.r, hp=u.hp, max_hp=u.max_hp,
            current_moves=u.current_moves, max_moves=u.max_moves,
            is_enemy=(u.player_id == p2.id)
        ) for u in units
    ]

    return GameState(
        game_id=game.id, turn=game.turn, winner_id=game.winner_id,
        player_gold=p1.gold, enemy_gold=p2.gold,
        units=unit_list, map_tiles=get_full_map(game.map_seed)
    )