const canvas = document.getElementById("gameCanvas");
const ctx = canvas.getContext("2d");
const HEX_SIZE = 40;
let gameState = null;
let selectedUnitId = null;
let recruitMode = null;
let camera = { x: 0, y: 0 };
let isDragging = false,
  lastMouse = { x: 0, y: 0 };

const animState = {};
const combatEffects = [];

let highlights = { moves: [], attacks: [] };

const UNIT_STATS = {
  settler: { moves: 2, range: 1 },
  infantry: { moves: 2, range: 2 },
  tank: { moves: 2, range: 3 },
  tower: { moves: 0, range: 4 },
  base: { moves: 0, range: 5 },
};

const ws = new WebSocket(`ws://${window.location.host}/ws/system`);

ws.onopen = () => {
  const el = document.getElementById("sys-status");
  el.innerText = "ONLINE";
  el.style.color = "#22c55e";
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  document.getElementById("sys-date").innerText = data.date;
  document.getElementById("sys-time").innerText = data.time;
  document.getElementById("sys-uptime").innerText = data.uptime;
  document.getElementById("sys-load").innerText = data.server_load;
};

ws.onclose = () => {
  const el = document.getElementById("sys-status");
  el.innerText = "OFFLINE";
  el.style.color = "#ef4444";
};

function resize() {
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  camera.x = canvas.width / 2;
  camera.y = canvas.height / 2;
}
window.addEventListener("resize", resize);
resize();

function lerp(start, end, t) {
  return start * (1 - t) + end * t;
}

function hexDistance(aq, ar, bq, br) {
  return (
    (Math.abs(aq - bq) + Math.abs(aq + ar - bq - br) + Math.abs(ar - br)) / 2
  );
}

function calculateHighlights(unit) {
  highlights = { moves: [], attacks: [] };
  if (!unit || unit.current_moves <= 0) return;

  const stats = UNIT_STATS[unit.unit_type] || UNIT_STATS["infantry"];

  gameState.units.forEach((target) => {
    if (target.is_enemy) {
      const dist = hexDistance(unit.q, unit.r, target.q, target.r);
      if (dist <= stats.range) {
        highlights.attacks.push({ q: target.q, r: target.r });
      }
    }
  });

  if (unit.unit_type === "base" || unit.unit_type === "tower") return;

  let queue = [{ q: unit.q, r: unit.r, moves: unit.current_moves }];
  let visited = new Set();
  visited.add(`${unit.q},${unit.r}`);

  while (queue.length > 0) {
    let curr = queue.shift();

    const neighbors = [
      { q: curr.q + 1, r: curr.r },
      { q: curr.q + 1, r: curr.r - 1 },
      { q: curr.q, r: curr.r - 1 },
      { q: curr.q - 1, r: curr.r },
      { q: curr.q - 1, r: curr.r + 1 },
      { q: curr.q, r: curr.r + 1 },
    ];

    for (let n of neighbors) {
      const key = `${n.q},${n.r}`;
      if (visited.has(key)) continue;

      const tile = gameState.map_tiles.find((t) => t.q === n.q && t.r === n.r);
      if (!tile) continue;
      if (tile.type === "water") continue;

      const occupiedByAlly = gameState.units.find(
        (u) => u.q === n.q && u.r === n.r && !u.is_enemy
      );
      if (occupiedByAlly) continue;

      if (curr.moves > 0) {
        visited.add(key);

        const occupiedByEnemy = gameState.units.find(
          (u) => u.q === n.q && u.r === n.r && u.is_enemy
        );
        if (!occupiedByEnemy) {
          highlights.moves.push({ q: n.q, r: n.r });
          if (curr.moves > 1) {
            queue.push({ q: n.q, r: n.r, moves: curr.moves - 1 });
          }
        }
      }
    }
  }
}

function updateAnimations() {
  if (!gameState) return;
  const now = Date.now();
  gameState.units.forEach((u) => {
    const target = hexToPixel(u.q, u.r);
    if (!animState[u.id])
      animState[u.id] = {
        x: target.x,
        y: target.y,
        tx: target.x,
        ty: target.y,
        start: 0,
      };
    else {
      const curr = animState[u.id];
      if (curr.tx !== target.x || curr.ty !== target.y) {
        curr.tx = target.x;
        curr.ty = target.y;
        curr.start = now;
      }
      let t = (now - curr.start) / 200;
      if (t > 1) t = 1;
      t = 1 - Math.pow(1 - t, 3);
      curr.x = lerp(curr.x, curr.tx, t);
      curr.y = lerp(curr.y, curr.ty, t);
    }
  });
}

function spawnAttackEffect(attacker, target, type) {
  const start = hexToPixel(attacker.q, attacker.r);
  const end = hexToPixel(target.q, target.r);
  combatEffects.push({
    sx: start.x,
    sy: start.y,
    ex: end.x,
    ey: end.y,
    startTime: Date.now(),
    duration: type === "base" ? 500 : 300,
    type: type,
  });
}

function gameLoop() {
  updateAnimations();
  render();
  requestAnimationFrame(gameLoop);
}

async function api(url, data = {}) {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const err = await res.json();
      const t = document.getElementById("toast");
      t.innerText = err.detail;
      t.style.display = "block";
      setTimeout(() => (t.style.display = "none"), 2000);
      return null;
    }
    return await res.json();
  } catch (e) {
    console.error(e);
  }
}

async function init() {
  gameState = await api("/game/new");
  gameLoop();
}

async function endTurn() {
  gameState = await api(`/action/end-turn/${gameState.game_id}`);
  selectedUnitId = null;
  highlights = { moves: [], attacks: [] };
  checkWin();
}

function setRecruit(type) {
  if (recruitMode === type) recruitMode = null;
  else recruitMode = type;
  document
    .querySelectorAll("button")
    .forEach((b) => b.classList.remove("active"));
  if (recruitMode) event.target.classList.add("active");
  selectedUnitId = null;
  highlights = { moves: [], attacks: [] };
}

function checkWin() {
  if (gameState.winner_id) {
    document.getElementById("game-over-modal").style.display = "flex";
    const myBase = gameState.units.find(
      (u) => !u.is_enemy && u.unit_type === "base"
    );
    const t = document.getElementById("go-msg");
    if (myBase) {
      t.innerText = "ZWYCIĘSTWO";
      t.style.color = "#0ea5e9";
    } else {
      t.innerText = "PORAŻKA";
      t.style.color = "#ef4444";
    }
  }
}

canvas.addEventListener("mousedown", (e) => {
  isDragging = true;
  lastMouse = { x: e.clientX, y: e.clientY };
});
canvas.addEventListener("mousemove", (e) => {
  if (isDragging) {
    camera.x += e.clientX - lastMouse.x;
    camera.y += e.clientY - lastMouse.y;
    lastMouse = { x: e.clientX, y: e.clientY };
  }
});
canvas.addEventListener("mouseup", (e) => {
  isDragging = false;
  if (Math.hypot(e.clientX - lastMouse.x, e.clientY - lastMouse.y) < 5)
    handleClick(e);
});

async function handleClick(e) {
  const x = e.clientX - camera.x;
  const y = e.clientY - camera.y;
  const q = Math.round(((2 / 3) * x) / HEX_SIZE);
  const r = Math.round(((-1 / 3) * x + (Math.sqrt(3) / 3) * y) / HEX_SIZE);

  if (recruitMode) {
    const s = await api("/action/recruit", {
      game_id: gameState.game_id,
      unit_type: recruitMode,
      target_q: q,
      target_r: r,
    });
    if (s) {
      gameState = s;
      recruitMode = null;
      document
        .querySelectorAll("button")
        .forEach((b) => b.classList.remove("active"));
    }
    return;
  }

  const u = gameState.units.find((u) => u.q === q && u.r === r);

  if (u && !u.is_enemy) {
    selectedUnitId = u.id;
    calculateHighlights(u);
    return;
  }

  if (selectedUnitId) {
    const myUnit = gameState.units.find((u) => u.id === selectedUnitId);

    if (!myUnit || myUnit.current_moves <= 0) return;

    const stats = UNIT_STATS[myUnit.unit_type] || UNIT_STATS["infantry"];
    const dist = hexDistance(myUnit.q, myUnit.r, q, r);

    if (myUnit && myUnit.unit_type === "base" && u && u.is_enemy) {
      spawnAttackEffect(myUnit, u, "base");
      const s = await api("/action/base_attack", {
        game_id: gameState.game_id,
        base_id: myUnit.id,
        target_id: u.id,
      });
      if (s) {
        gameState = s;
        calculateHighlights(myUnit);
      }
      return;
    }

    if (u && u.is_enemy) {
      if (dist <= stats.range) {
        spawnAttackEffect(myUnit, u, "unit");
      }
    }

    const s = await api("/action/move", {
      game_id: gameState.game_id,
      unit_id: selectedUnitId,
      target_q: q,
      target_r: r,
    });
    if (s) {
      gameState = s;
      const updatedUnit = s.units.find((unit) => unit.id === selectedUnitId);
      if (updatedUnit) calculateHighlights(updatedUnit);
      else {
        selectedUnitId = null;
        highlights = { moves: [], attacks: [] };
      }
      checkWin();
    }
  }
}

function hexToPixel(q, r) {
  return {
    x: HEX_SIZE * 1.5 * q,
    y: HEX_SIZE * Math.sqrt(3) * (r + q / 2),
  };
}

function drawHex(x, y, color, highlight = null) {
  x += camera.x;
  y += camera.y;
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i;
    ctx.lineTo(x + HEX_SIZE * Math.cos(a), y + HEX_SIZE * Math.sin(a));
  }
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();

  if (highlight) {
    ctx.fillStyle = highlight;
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = highlight.replace("0.3", "0.8").replace("0.5", "1.0");
    ctx.stroke();
  }

  ctx.strokeStyle = "rgba(0,0,0,0.4)";
  ctx.lineWidth = 2;
  ctx.stroke();
}

function drawUnit(u) {
  const anim = animState[u.id];
  if (!anim) return;
  const x = anim.x + camera.x;
  const y = anim.y + camera.y;
  const isSel = u.id === selectedUnitId;
  const color = u.is_enemy ? "#ef4444" : "#0ea5e9";

  if (isSel) {
    ctx.beginPath();
    ctx.arc(x, y, HEX_SIZE, 0, Math.PI * 2);
    ctx.strokeStyle = "white";
    ctx.lineWidth = 3;
    ctx.stroke();

    const stats = UNIT_STATS[u.unit_type] || UNIT_STATS["infantry"];
    ctx.beginPath();
    ctx.arc(x, y, HEX_SIZE * 1.7 * stats.range, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.2)";
    ctx.lineWidth = 1;
    ctx.setLineDash([5, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  ctx.fillStyle = color;
  ctx.shadowBlur = 10;
  ctx.shadowColor = "black";

  if (u.unit_type === "base") {
    ctx.fillRect(x - 30, y - 30, 60, 60);
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(x - 10, y - 40, 20, 20);
    ctx.beginPath();
    ctx.arc(x, y, 10, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  } else if (u.unit_type === "tower") {
    ctx.beginPath();
    ctx.moveTo(x, y - 30);
    ctx.lineTo(x + 10, y + 20);
    ctx.lineTo(x - 10, y + 20);
    ctx.fill();
    ctx.fillStyle = "#f59e0b";
    ctx.beginPath();
    ctx.arc(x, y - 30, 6, 0, Math.PI * 2);
    ctx.fill();
  } else if (u.unit_type === "tank") {
    ctx.fillRect(x - 18, y - 12, 36, 24);
    ctx.fillStyle = "#1e293b";
    ctx.beginPath();
    ctx.arc(x, y, 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + 22, y);
    ctx.stroke();
  } else if (u.unit_type === "infantry") {
    ctx.beginPath();
    ctx.arc(x, y - 8, 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x - 8, y + 6, 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x + 8, y + 6, 6, 0, Math.PI * 2);
    ctx.fill();
  } else if (u.unit_type === "settler") {
    ctx.fillRect(x - 15, y - 8, 30, 16);
    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.arc(x - 10, y + 8, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x + 10, y + 8, 5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.shadowBlur = 0;

  const hpPct = u.hp / u.max_hp;
  const barW = u.unit_type === "base" ? 60 : 30;
  const barY = y - (u.unit_type === "base" ? 50 : 25);
  ctx.fillStyle = "black";
  ctx.fillRect(x - barW / 2 - 2, barY - 2, barW + 4, 8);
  ctx.fillStyle = "#ef4444";
  ctx.fillRect(x - barW / 2, barY, barW, 4);
  ctx.fillStyle = "#22c55e";
  ctx.fillRect(x - barW / 2, barY, barW * hpPct, 4);

  if (u.unit_type !== "base" && u.unit_type !== "tower") {
    for (let i = 0; i < u.max_moves; i++) {
      ctx.beginPath();
      ctx.arc(x - (u.max_moves - 1) * 5 + i * 10, y + 25, 3, 0, Math.PI * 2);
      ctx.fillStyle = i < u.current_moves ? "#3b82f6" : "#334155";
      ctx.fill();
      ctx.strokeStyle = "black";
      ctx.stroke();
    }
  }
}

function drawEffects() {
  const now = Date.now();
  for (let i = combatEffects.length - 1; i >= 0; i--) {
    const fx = combatEffects[i];
    const elapsed = now - fx.startTime;

    if (elapsed > fx.duration) {
      combatEffects.splice(i, 1);
      continue;
    }

    const t = elapsed / fx.duration;
    const startX = fx.sx + camera.x;
    const startY = fx.sy + camera.y;
    const endX = fx.ex + camera.x;
    const endY = fx.ey + camera.y;

    if (fx.type === "base") {
      ctx.beginPath();
      ctx.moveTo(startX, startY);
      ctx.lineTo(endX, endY);
      ctx.strokeStyle = `rgba(234, 179, 8, ${1 - t})`;
      ctx.lineWidth = 10 * (1 - t);
      ctx.lineCap = "round";
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(startX, startY);
      ctx.lineTo(endX, endY);
      ctx.strokeStyle = `rgba(255, 255, 255, ${1 - t})`;
      ctx.lineWidth = 4 * (1 - t);
      ctx.stroke();
    } else {
      const curX = lerp(startX, endX, t);
      const curY = lerp(startY, endY, t);

      ctx.beginPath();
      ctx.arc(curX, curY, 5, 0, Math.PI * 2);
      ctx.fillStyle = "#facc15";
      ctx.fill();
      ctx.shadowBlur = 10;
      ctx.shadowColor = "orange";
      ctx.stroke();
      ctx.shadowBlur = 0;
    }
  }
}

function render() {
  ctx.fillStyle = "#020617";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (!gameState) return;
  document.getElementById("gold").innerText = gameState.player_gold;
  document.getElementById("turn").innerText = gameState.turn;

  gameState.map_tiles.forEach((t) => {
    const pos = hexToPixel(t.q, t.r);
    if (
      pos.x + camera.x < -60 ||
      pos.x + camera.x > canvas.width + 60 ||
      pos.y + camera.y < -60 ||
      pos.y + camera.y > canvas.height + 60
    )
      return;
    let c = "#166534";
    if (t.type === "water") c = "#1e3a8a";
    if (t.type === "gold") c = "#854d0e";
    if (t.type === "bridge") c = "#78350f";
    if (t.type === "forest") c = "#14532d";

    let hl = null;
    if (highlights.moves.some((m) => m.q === t.q && m.r === t.r)) {
      hl = "rgba(34, 197, 94, 0.3)"; 
    } else if (highlights.attacks.some((a) => a.q === t.q && a.r === t.r)) {
      hl = "rgba(239, 68, 68, 0.5)"; 
    }

    drawHex(pos.x, pos.y, c, hl);

    if (t.type === "gold") {
      ctx.fillStyle = "#fbbf24";
      ctx.beginPath();
      ctx.moveTo(pos.x + camera.x, pos.y + camera.y - 10);
      ctx.lineTo(pos.x + camera.x + 8, pos.y + camera.y + 5);
      ctx.lineTo(pos.x + camera.x - 8, pos.y + camera.y + 5);
      ctx.fill();
    }
  });

  const sorted = [...gameState.units].sort((a, b) =>
    a.unit_type === "base" ? -1 : 1
  );
  sorted.forEach((u) => drawUnit(u));
  drawEffects();
}

init();
