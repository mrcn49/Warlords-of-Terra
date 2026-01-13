"""Moduł definiujący schematy danych"""
from pydantic import BaseModel
from typing import List, Optional


class UnitSchema(BaseModel):
    """Model reprezentujący pojedynczą jednostkę na mapie."""
    id: int
    player_id: int
    unit_type: str
    q: int
    r: int
    hp: int
    max_hp: int
    current_moves: int
    max_moves: int
    is_enemy: bool = False


class GameState(BaseModel):
    """
    Model pełnego stanu gry przesyłany do klienta.
    Zawiera informacje o turze, zasobach, jednostkach i mapie.
    """
    game_id: int
    turn: int
    winner_id: Optional[int]
    player_gold: int
    enemy_gold: int
    units: List[UnitSchema]
    map_tiles: List[dict]


class ActionMove(BaseModel):
    """Schemat danych wejściowych dla akcji ruchu lub ataku jednostką."""
    game_id: int
    unit_id: int
    target_q: int
    target_r: int


class ActionRecruit(BaseModel):
    """Schemat danych wejściowych dla akcji rekrutacji jednostki."""
    game_id: int
    unit_type: str
    target_q: int
    target_r: int


class ActionBaseAttack(BaseModel):
    """Schemat danych wejściowych dla specjalnego ataku bazy."""
    game_id: int
    base_id: int
    target_id: int