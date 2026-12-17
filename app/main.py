"""FastAPI application."""
from contextlib import asynccontextmanager
from pathlib import Path

import jwt
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from . import auth, users
from .config import get_settings
from .db import init_db, make_pool
from .providers import make_provider
from .service import DuplicateDocument, KnowledgeService

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class NewUser(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{3,40}$")
    password: str = Field(min_length=8, max_length=72)
    role: str = Field(default="employee", pattern="^(admin|employee)$")
    departments: list[str] = []


def split_csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app):
        if len(settings.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be set to at least 32 characters")
        provider = make_provider(settings)
        init_db(settings.database_url, settings.embedding_dim)
        app.state.pool = make_pool(settings.database_url)
        app.state.service = KnowledgeService(app.state.pool, provider, settings)
        yield
        app.state.pool.close()

    app = FastAPI(title="Enterprise Knowledge Assistant", lifespan=lifespan)

    def current_user(token: str = Depends(oauth2)) -> dict:
        try:
            username = auth.decode_token(token, settings.jwt_secret)
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid or expired token")
        # Re-read the user so role/department changes apply immediately.
        user = users.get_user(app.state.pool, username)
        if not user:
            raise HTTPException(401, "User no longer exists")
        return user

    def admin_user(user: dict = Depends(current_user)) -> dict:
        if user["role"] != "admin":
            raise HTTPException(403, "Admin role required")
        return user

    @app.get("/health")
    def health():
        with app.state.pool.connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    @app.post("/auth/login")
    def login(form: OAuth2PasswordRequestForm = Depends()):
        user = users.get_user(app.state.pool, form.username)
        if not user or not auth.verify_password(form.password, user["password_hash"]):
            raise HTTPException(401, "Wrong username or password")
        token = auth.create_token(
            user["username"], settings.jwt_secret, settings.token_ttl_minutes
        )
        return {"access_token": token, "token_type": "bearer"}

    @app.get("/me")
    def me(user: dict = Depends(current_user)):
        return {k: user[k] for k in ("username", "role", "departments")}

    @app.post("/users", status_code=201)
    def add_user(body: NewUser, _: dict = Depends(admin_user)):
        try:
            created = users.create_user(
                app.state.pool, body.username, body.password, body.role, body.departments
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        if not created:
            raise HTTPException(409, "Username already exists")
        return {"username": body.username}

    @app.post("/documents", status_code=201)
    def upload(
        file: UploadFile = File(...),
        departments: str = Form(..., description="Comma separated, e.g. hr,finance"),
        allowed_users: str = Form(""),
        user: dict = Depends(admin_user),
    ):
        limit = settings.max_upload_mb * 1024 * 1024
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
        try:
            return app.state.service.ingest(
                Path(file.filename or "").name, data, split_csv(departments),
                user["username"], split_csv(allowed_users),
            )
        except DuplicateDocument as exc:
            raise HTTPException(409, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    @app.get("/documents")
    def documents(user: dict = Depends(current_user)):
        return app.state.service.list_documents(user)

    @app.delete("/documents/{document_id}", status_code=204)
    def delete(document_id: int, _: dict = Depends(admin_user)):
        if not app.state.service.delete_document(document_id):
            raise HTTPException(404, "Document not found")

    @app.post("/ask")
    def ask(body: Question, user: dict = Depends(current_user)):
        return app.state.service.ask(body.question, user)

    return app


app = create_app()
