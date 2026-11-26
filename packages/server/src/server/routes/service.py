"""Service-to-service endpoints for vybd-agent (bearer BUILDER_SERVICE_TOKEN)."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from server.auth import ServiceDep, SessionDep, SvcDep
from server.envelope import ok
from server.errors import ApiError
from server.models import User
from server.routes.auth import EMAIL_RE, user_out

router = APIRouter(prefix="/v1/service", tags=["service"])


class ServiceUserIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=255)


@router.post("/users")
def upsert_user(body: ServiceUserIn, _: ServiceDep, s: SessionDep, svc: SvcDep) -> dict:
    """Find or create the user for this email. Never 409s; an existing name is kept."""
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise ApiError(422, "invalid_email", "Not a valid email address", field="email")
    user = s.scalars(select(User).where(User.email == email)).first()
    if user is None:
        name = (body.display_name or "").strip() or email.split("@", 1)[0]
        user = User(email=email, display_name=name)
        s.add(user)
        s.commit()
    return ok({"user": user_out(user, svc)})
