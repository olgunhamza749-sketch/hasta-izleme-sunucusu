import os, sqlite3, secrets, hashlib, hmac, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parent
DB=os.getenv("DATABASE_PATH",str(ROOT/"events.db"))
KEY=os.getenv("EVENT_API_KEY","")
app=FastAPI(title="Hasta İzleme Sunucusu",version="1.0.0")
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")

class Event(BaseModel):
    room_id:str=Field(min_length=1,max_length=50)
    event_type:str=Field(min_length=1,max_length=80)
    risk_level:str="bilgi"
    message:str=""
    source:str="spyder"
    timestamp:Optional[str]=None

def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with db() as c:
    c.execute("""CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,room_id TEXT,event_type TEXT,risk_level TEXT,message TEXT,source TEXT,timestamp TEXT,received_at TEXT)""")

# Yönetici oturumu: Render Environment değişkenlerinden yapılandırılır.
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SESSION_TTL = 8 * 60 * 60
sessions = {}       # token -> {username, expires}
ws_tickets = {}     # one-time ticket -> {username, expires}

def require_admin(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Oturum gerekli")
    token = authorization[7:].strip()
    data = sessions.get(token)
    if not data or data["expires"] < time.time():
        sessions.pop(token, None)
        raise HTTPException(401, "Oturum geçersiz veya süresi dolmuş")
    return data

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)

@app.post("/api/v1/auth/login")
def login(body: LoginRequest):
    if not ADMIN_PASSWORD:
        raise HTTPException(503, "Yönetici parolası Render Environment bölümünde yapılandırılmamış")
    # Sabit zamanlı karşılaştırma ile kullanıcı adı/parola kontrolü.
    valid_user = hmac.compare_digest(body.username, ADMIN_USERNAME)
    valid_pass = hmac.compare_digest(body.password, ADMIN_PASSWORD)
    if not (valid_user and valid_pass):
        raise HTTPException(401, "Kullanıcı adı veya parola hatalı")
    token = secrets.token_urlsafe(40)
    expires = time.time() + SESSION_TTL
    sessions[token] = {"username": ADMIN_USERNAME, "expires": expires}
    from datetime import datetime, timezone
    return {"accessToken": token, "expiresAt": datetime.fromtimestamp(expires, timezone.utc).isoformat(),
            "user": {"displayName": "Yönetici", "permissions": ["patients:write", "rooms:write"]}}

@app.post("/api/v1/auth/logout")
def logout(user=Depends(require_admin), authorization: Optional[str] = Header(default=None)):
    token = authorization[7:].strip()
    sessions.pop(token, None)
    return {"ok": True}

@app.post("/api/v1/auth/ws-ticket")
def create_ws_ticket(user=Depends(require_admin)):
    ticket = secrets.token_urlsafe(24)
    ws_tickets[ticket] = {"username": user["username"], "expires": time.time() + 30}
    from datetime import datetime, timezone
    return {"ticket": ticket, "expiresAt": datetime.fromtimestamp(ws_tickets[ticket]["expires"], timezone.utc).isoformat()}

clients=set()
@app.get("/")
def home(): return FileResponse(ROOT/"static"/"index.html")
@app.get("/health")
def health(): return {"status":"ok","service":"hasta-izleme-sunucusu"}
@app.get("/api/events")
def get_events(limit:int=100):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?",(max(1,min(limit,500)),))]
@app.post("/api/events")
async def post_event(e:Event,x_api_key:Optional[str]=Header(default=None)):
    if KEY and x_api_key!=KEY: raise HTTPException(401,"Geçersiz API anahtarı")
    received=datetime.now(timezone.utc).isoformat()
    with db() as c:
        cur=c.execute("INSERT INTO events(room_id,event_type,risk_level,message,source,timestamp,received_at) VALUES(?,?,?,?,?,?,?)",(e.room_id,e.event_type,e.risk_level,e.message,e.source,e.timestamp,received))
        item={"id":cur.lastrowid,**e.model_dump(),"received_at":received}
    dead=[]
    for ws in list(clients):
        try: await ws.send_json({"kind":"new_event","event":item})
        except Exception: dead.append(ws)
    for ws in dead: clients.discard(ws)
    return item
@app.websocket("/ws")
async def socket(ws:WebSocket):
    await ws.accept(); clients.add(ws)
    try:
        while True: await ws.receive_text()
    except WebSocketDisconnect: clients.discard(ws)

@app.websocket("/ws/events")
async def mobile_socket(ws: WebSocket, ticket: str):
    record = ws_tickets.pop(ticket, None)
    if not record or record["expires"] < time.time():
        await ws.close(code=4401)
        return
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)
