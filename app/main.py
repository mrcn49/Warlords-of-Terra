"""Główny plik konfiguracyjny aplikacji"""
import os
import random
import datetime
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.database import engine, Base
from app.routers import game, actions

current_dir = os.path.dirname(os.path.abspath(__file__))
static_path = os.path.join(current_dir, "static")
SERVER_START_TIME = datetime.datetime.now()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Zarządza cyklem życia aplikacji.
    Tworzy tabele w bazie danych przy starcie serwera.
    """
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Warlords Final", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(game.router)
app.include_router(actions.router)

app.mount("/static", StaticFiles(directory=static_path), name="static")


@app.get("/")
async def read_root() -> FileResponse:
    """
    Serwuje stronę główną aplikacji.

    Returns:
        FileResponse: Plik index.html.
    """
    return FileResponse(os.path.join(static_path, "index.html"))


@app.get("/style.css")
async def get_css() -> FileResponse:
    """
    Udostępnia plik stylów CSS.

    Returns:
        FileResponse: Plik style.css.
    """
    return FileResponse(os.path.join(static_path, "style.css"))


@app.get("/script.js")
async def get_js() -> FileResponse:
    """
    Udostępnia skrypt logiki klienta.

    Returns:
        FileResponse: Plik script.js.
    """
    return FileResponse(os.path.join(static_path, "script.js"))


@app.websocket("/ws/system")
async def websocket_endpoint(websocket: WebSocket):
    """
    Obsługuje połączenie WebSocket przesyłające status serwera.
    Wysyła dane o czasie pracy i obciążeniu w pętli co 1 sekundę.

    Args:
        websocket (WebSocket): Obiekt połączenia WebSocket.
    """
    await websocket.accept()
    try:
        while True:
            now = datetime.datetime.now()
            uptime = now - SERVER_START_TIME
            data = {
                "status": "ONLINE",
                "date": now.strftime("%Y-%m-%d"),
                "time": now.strftime("%H:%M:%S"),
                "uptime": str(uptime).split('.')[0],
                "server_load": f"{random.randint(12, 34)}%"
            }
            await websocket.send_json(data)
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass