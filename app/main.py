import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import gemini
from .config import COOKIE_SECURE, DAILY_MESSAGE_LIMIT, SECRET_KEY
from .db import Base, Conversation, Message, Usage, User, engine, get_db, now

log = logging.getLogger("novaai")
STATIC = Path(__file__).resolve().parent.parent / "static"
COOKIE = "novaai_session"
MAX_AGE = 60 * 60 * 24 * 7
signer = URLSafeTimedSerializer(SECRET_KEY, salt="session")
DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt())
login_attempts: dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="NovaAI", lifespan=lifespan)


class Signup(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v):
        if not v.strip():
            raise ValueError("Name cannot be blank")
        return v.strip()

    @field_validator("password")
    @classmethod
    def bcrypt_limit(cls, v):
        if len(v.encode()) > 72:  # bcrypt's limit is in bytes
            raise ValueError("Password is too long")
        return v


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None  # None starts a new chat


MAX_CONVERSATIONS = 50


def start_session(response: Response, user: User):
    response.set_cookie(COOKIE, signer.dumps(user.id), max_age=MAX_AGE,
                        httponly=True, samesite="strict", secure=COOKIE_SECURE)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    try:
        user_id = signer.loads(request.cookies.get(COOKIE, ""), max_age=MAX_AGE)
    except BadSignature:
        raise HTTPException(401, "Please log in")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(401, "Please log in")
    return user


def public(user: User):
    return {"name": user.name, "email": user.email}


@app.post("/api/signup", status_code=201)
def signup(data: Signup, response: Response, db: Session = Depends(get_db)):
    user = User(name=data.name, email=data.email.lower(),
                password_hash=bcrypt.hashpw(data.password.encode(), bcrypt.gensalt()).decode())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    start_session(response, user)
    return public(user)


@app.post("/api/login")
def login(data: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower()
    key = f"{request.client.host if request.client else '?'}:{email}"
    attempts = login_attempts[key]
    while attempts and time.monotonic() - attempts[0] > 300:
        attempts.popleft()
    if len(attempts) >= 5:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes")
    user = db.scalar(select(User).where(User.email == email))
    password = data.password.encode()[:72]
    valid = bcrypt.checkpw(password, user.password_hash.encode() if user else DUMMY_HASH)
    if not user or not valid:
        attempts.append(time.monotonic())
        raise HTTPException(401, "Incorrect email or password")
    attempts.clear()
    start_session(response, user)
    return public(user)


@app.post("/api/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE)


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return public(user)


def owned_conversation(db: Session, user: User, conversation_id: int) -> Conversation:
    conv = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user.id))
    if not conv:
        raise HTTPException(404, "Chat not found")
    return conv


def make_title(text: str) -> str:
    title = " ".join(text.split())
    return title[:40] + "…" if len(title) > 40 else title


@app.get("/api/conversations")
def conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc(), Conversation.id.desc())).all()
    return [{"id": c.id, "title": c.title} for c in rows]


@app.get("/api/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: int, user: User = Depends(current_user),
                          db: Session = Depends(get_db)):
    conv = owned_conversation(db, user, conversation_id)
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id)
                      .order_by(Message.id.desc()).limit(200)).all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    conv = owned_conversation(db, user, conversation_id)
    db.execute(delete(Message).where(Message.conversation_id == conv.id))
    db.delete(conv)
    db.commit()


@app.post("/api/chat")
def chat(data: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    text = data.message.strip()
    if not text:
        raise HTTPException(422, "Message cannot be blank")
    conv_id = None
    history = []
    if data.conversation_id is not None:
        conv_id = owned_conversation(db, user, data.conversation_id).id
        rows = db.scalars(select(Message).where(Message.conversation_id == conv_id)
                          .order_by(Message.id.desc()).limit(20)).all()
        history = [(m.role, m.content) for m in reversed(rows)]
    else:
        count = db.scalar(select(func.count()).select_from(Conversation)
                          .where(Conversation.user_id == user.id))
        if count >= MAX_CONVERSATIONS:
            raise HTTPException(400, "Chat limit reached. Delete an old chat first")
    used = db.scalar(select(func.count()).select_from(Usage).where(
        Usage.user_id == user.id, Usage.created_at > now() - timedelta(days=1)))
    if used >= DAILY_MESSAGE_LIMIT:
        raise HTTPException(429, "Daily message limit reached")
    history.append(("user", text))
    db.add(Usage(user_id=user.id))  # count the attempt, even if Gemini fails
    db.commit()  # also releases the connection while waiting on Gemini
    try:
        reply = gemini.generate_reply(history)
    except Exception:
        log.exception("Gemini request failed")
        raise HTTPException(502, "NovaAI could not reply. Please try again")
    reply = reply[:15000]  # fits MySQL TEXT (65,535 bytes)
    if conv_id is None:
        conv = Conversation(user_id=user.id, title=make_title(text))
        db.add(conv)
        db.flush()
    else:
        conv = db.scalar(select(Conversation).where(
            Conversation.id == conv_id, Conversation.user_id == user.id))
        if not conv:  # deleted while Gemini was answering
            raise HTTPException(404, "Chat not found")
    conv.updated_at = now()
    db.add(Message(user_id=user.id, conversation_id=conv.id, role="user", content=text))
    db.add(Message(user_id=user.id, conversation_id=conv.id, role="model", content=reply))
    db.commit()
    return {"reply": reply, "conversation_id": conv.id, "title": conv.title}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
