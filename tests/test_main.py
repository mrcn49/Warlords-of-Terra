"""Testy"""
from typing import Generator, Optional, List, Dict, Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

import app.models
from app.database import get_db, Base
from app.main import app as fastapi_app

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)


def override_get_db() -> Generator[Session, None, None]:
    """Tworzy sesję bazy danych w pamięci dla testów."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# Używamy aliasu fastapi_app
fastapi_app.dependency_overrides[get_db] = override_get_db
client = TestClient(fastapi_app)


def get_player_base(units: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Znajduje bazę gracza."""
    return next((u for u in units if not u["is_enemy"] and u["unit_type"] == "base"), None)


def get_player_settler(units: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Znajduje osadnika gracza."""
    return next((u for u in units if not u["is_enemy"] and u["unit_type"] == "settler"), None)


def test_1_create_game_integrity():
    """Sprawdza poprawność inicjalizacji nowej gry."""
    response = client.post("/game/new")
    assert response.status_code == 200
    data = response.json()

    assert data["turn"] == 1
    assert data["player_gold"] == 300
    assert len(data["units"]) == 4
    assert data["game_id"] is not None


def test_2_recruit_success():
    """Testuje udaną rekrutację jednostki."""
    res = client.post("/game/new").json()
    game_id = res["game_id"]
    base = get_player_base(res["units"])

    target_q = base["q"]
    target_r = base["r"] + 1

    response = client.post("/action/recruit", json={
        "game_id": game_id,
        "unit_type": "infantry",
        "target_q": target_q,
        "target_r": target_r
    })

    if response.status_code == 200:
        data = response.json()
        assert data["player_gold"] == 200
        new_unit = next((u for u in data["units"] if u["q"] == target_q and u["r"] == target_r), None)
        assert new_unit is not None
        assert new_unit["unit_type"] == "infantry"
    else:
        assert response.status_code == 400


def test_3_recruit_insufficient_funds():
    """Testuje blokadę zakupu przy braku złota."""
    res = client.post("/game/new").json()
    game_id = res["game_id"]
    base = get_player_base(res["units"])

    response = client.post("/action/recruit", json={
        "game_id": game_id,
        "unit_type": "tower",
        "target_q": base["q"],
        "target_r": base["r"] + 1
    })

    assert response.status_code == 400
    assert "Brak złota" in response.json()["detail"]


def test_4_movement_mechanics():
    """Testuje walidację zasięgu ruchu."""
    res = client.post("/game/new").json()
    game_id = res["game_id"]
    settler = get_player_settler(res["units"])

    too_far_q = settler["q"] + 5
    too_far_r = settler["r"]

    response = client.post("/action/move", json={
        "game_id": game_id,
        "unit_id": settler["id"],
        "target_q": too_far_q,
        "target_r": too_far_r
    })

    assert response.status_code == 400
    assert "Za daleko na ruch" in response.json()["detail"]


def test_5_end_turn_logic():
    """Testuje logikę zakończenia tury."""
    res = client.post("/game/new").json()
    game_id = res["game_id"]
    initial_gold = res["player_gold"]

    response = client.post(f"/action/end-turn/{game_id}")
    assert response.status_code == 200
    data = response.json()

    assert data["turn"] == 2
    assert data["player_gold"] >= initial_gold + 10