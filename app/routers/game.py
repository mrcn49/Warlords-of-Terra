"""Router zarządzający cyklem życia gry."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import GameState
from app.utils import build_response
import app.services as services

router = APIRouter()


@router.post("/game/new", response_model=GameState)
def new_game(db: Session = Depends(get_db)) -> GameState:
    """
    Tworzy nową instancję gry, resetując planszę i jednostki.

    Args:
        db (Session): Sesja bazy danych.

    Returns:
        GameState: Początkowy stan nowej gry.
    """
    game_id = services.create_new_game(db)
    return build_response(db, game_id)

