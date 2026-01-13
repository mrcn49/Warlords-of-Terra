"""Moduł definiujący modele bazy danych dla gry."""
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base


class Game(Base):
    """Reprezentuje stan globalny pojedynczej rozgrywki."""
    __tablename__ = "games"
    id = Column(Integer, primary_key=True, index=True)
    turn = Column(Integer, default=1)
    winner_id = Column(Integer, nullable=True)
    map_seed = Column(Integer, default=0)

    players = relationship("Player", back_populates="game", cascade="all, delete-orphan")
    entities = relationship("HexEntity", back_populates="game", cascade="all, delete-orphan")


class Player(Base):
    """Reprezentuje uczestnika gry (gracza ludzkiego lub bota)."""
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    game_id = Column(Integer, ForeignKey("games.id"))
    is_bot = Column(Boolean, default=False)
    gold = Column(Integer, default=600)

    game = relationship("Game", back_populates="players")
    entities = relationship("HexEntity", back_populates="player")


class HexEntity(Base):
    """Reprezentuje jednostkę lub budynek na mapie heksagonalnej."""
    __tablename__ = "entities"
    id = Column(Integer, primary_key=True, index=True)
    game_id = Column(Integer, ForeignKey("games.id"))
    player_id = Column(Integer, ForeignKey("players.id"))

    unit_type = Column(String)
    q = Column(Integer)
    r = Column(Integer)

    hp = Column(Integer, default=10)
    max_hp = Column(Integer, default=10)
    max_moves = Column(Integer, default=1)
    current_moves = Column(Integer, default=0)

    game = relationship("Game", back_populates="entities")
    player = relationship("Player", back_populates="entities")