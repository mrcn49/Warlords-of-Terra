"""Router obsługujący akcje gracza: ruch, atak, rekrutację i koniec tury."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import GameState, ActionMove, ActionRecruit, ActionBaseAttack
from app.utils import build_response
import app.services as services

router = APIRouter(prefix="/action")


@router.post("/move", response_model=GameState)
def move_unit(action: ActionMove, db: Session = Depends(get_db)) -> GameState:
    """
    Wykonuje przemieszczenie jednostki lub atak na wroga.

    Args:
        action (ActionMove): Dane identyfikujące jednostkę i cel.
        db (Session): Sesja bazy danych.

    Returns:
        GameState: Zaktualizowany stan gry.
    """
    services.execute_move(
        db, action.game_id, action.unit_id,
        action.target_q, action.target_r
    )
    return build_response(db, action.game_id)


@router.post("/base_attack", response_model=GameState)
def base_attack(action: ActionBaseAttack, db: Session = Depends(get_db)) -> GameState:
    """
    Wykonuje atak dystansowy z bazy gracza.

    Args:
        action (ActionBaseAttack): ID bazy i ID celu.
        db (Session): Sesja bazy danych.

    Returns:
        GameState: Zaktualizowany stan gry.
    """
    services.execute_base_attack(
        db, action.game_id, action.base_id, action.target_id
    )
    return build_response(db, action.game_id)


@router.post("/recruit", response_model=GameState)
def recruit_unit(action: ActionRecruit, db: Session = Depends(get_db)) -> GameState:
    """
    Kupuje i stawia nową jednostkę na mapie.

    Args:
        action (ActionRecruit): Typ jednostki i miejsce spawnu.
        db (Session): Sesja bazy danych.

    Returns:
        GameState: Stan gry z nową jednostką i zaktualizowanym złotem.
    """
    services.execute_recruit(
        db, action.game_id, action.unit_type,
        action.target_q, action.target_r
    )
    return build_response(db, action.game_id)


@router.post("/end-turn/{game_id}", response_model=GameState)
def end_turn(game_id: int, db: Session = Depends(get_db)) -> GameState:
    """
    Finalizuje turę gracza i wykonuje ruchy bota.

    Args:
        game_id (int): ID gry.
        db (Session): Sesja bazy danych.

    Returns:
        GameState: Stan gry po wykonaniu tury przeciwnika.
    """
    services.process_end_turn(db, game_id)
    return build_response(db, game_id)