from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from brain import BriefSection
from server.auth import ActorDep, SessionDep, SvcDep, owned_brand
from server.envelope import action, ok
from server.errors import ApiError
from server.fields import FieldValue, brief_fields, section_for, values_of
from server.models import Attempt, Brand
from server.routes.common import brief_state, latest_version, next_step, next_version

router = APIRouter(prefix="/v1/brands", tags=["brands"])


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)


def brand_out(b: Brand) -> dict:
    return {"id": str(b.id), "name": b.name, "created_at": b.created_at.isoformat()}


@router.post("", status_code=201)
def create_brand(body: BrandIn, user: ActorDep, s: SessionDep, svc: SvcDep) -> dict:
    name = body.name.strip()
    if not name:
        raise ApiError(422, "invalid_name", "Brand name is empty", field="name")
    brand = Brand(owner_id=user.id, name=name)
    s.add(brand)
    s.flush()
    svc.brain.create_brand_space(str(brand.id))
    s.commit()
    state = brief_state(svc, s, brand)
    _, _, actions = next_step(svc, state)
    return ok(
        {"brand": brand_out(brand)},
        instructions=svc.instructions(
            "Brand created. Tell the founder the brief takes about 10 minutes, then start the "
            "first challenge with `vybd challenge next`."
        ),
        next_actions=[action("challenge.next"), *actions[1:]],
        progress=state.progress,
    )


@router.get("")
def list_brands(user: ActorDep, s: SessionDep) -> dict:
    brands = s.scalars(
        select(Brand).where(Brand.owner_id == user.id).order_by(Brand.created_at)
    ).all()
    return ok(
        {"brands": [brand_out(b) for b in brands]},
        next_actions=[action("brand.use", brand_id="<id>"), action("brand.create", name="Name")],
    )


def section_out(sec: BriefSection) -> dict:
    return {
        "key": sec.key,
        "title": sec.title,
        "claims": [{"id": c.id, "text": c.text, "kind": c.kind, "confidence": c.confidence}
                   for c in sec.claims],
    }


@router.get("/{brand_id}/brief")
def get_brief(brand_id: str, user: ActorDep, s: SessionDep, svc: SvcDep,
              section: str | None = None, format: str | None = None) -> dict:
    brand = owned_brand(s, user, brand_id)
    if format == "fields":
        return ok({"version": latest_version(s, brand),
                   "fields": brief_fields(svc.brain.brief(str(brand.id)))})
    state = brief_state(svc, s, brand)
    brief = state.brief
    sections = brief.sections + brief.other
    if section:
        sections = [x for x in sections if x.key == section]
        if not sections:
            raise ApiError(404, "not_found", f"section '{section}' not found")
    nxt, _, actions = next_step(svc, state)
    return ok(
        {
            "brand": brand_out(brand),
            "version": brief.version,
            "claim_count": brief.claim_count,
            "sections": [section_out(x) for x in sections],
            "empty_sections": brief.empty_sections,
            "markdown": brief.to_markdown(include_empty=True),
        },
        instructions="Show the founder the brief in plain language if they asked for it. "
                     "Don't edit it for them; changes go through challenge answers or notes.",
        next_actions=[action("challenge.next")] if nxt else actions,
        progress=state.progress,
    )


class BriefFieldsIn(BaseModel):
    fields: dict[str, FieldValue | None] = Field(max_length=50)
    source: str = Field(default="api", max_length=64)


@router.put("/{brand_id}/brief/fields")
def put_brief_fields(brand_id: str, body: BriefFieldsIn, user: ActorDep, s: SessionDep,
                     svc: SvcDep) -> dict:
    """Set brief sections from structured fields (vybd-agent). An empty value clears a section.

    Each field replaces its section's accepted claims as written (no curator call), and stands
    in for the matching challenge's answer so score and run eligibility follow the brief.
    """
    brand = owned_brand(s, user, brand_id)
    for key in body.fields:
        if not key or len(key) > 64 or not key.replace("_", "").isalnum():
            raise ApiError(422, "invalid_field", f"invalid field name '{key}'", field=key)

    for key, value in body.fields.items():
        values = values_of(value)
        svc.brain.set_section(str(brand.id), section_for(key), values, author=str(user.id),
                              source_ref=f"fields:{key}")
        ch = svc.catalog.get(key)
        if ch is None:
            continue
        s.execute(
            update(Attempt)
            .where(Attempt.brand_id == brand.id, Attempt.challenge_id == ch.id,
                   Attempt.is_current.is_(True))
            .values(is_current=False)
        )
        if values:
            s.add(Attempt(
                brand_id=brand.id, challenge_id=ch.id, challenge_version=ch.version,
                answer_text="\n".join(values), evidence=[], feedback={},
                ingest_result={"source": body.source}, is_current=True,
            ))

    version = next_version(s, brand, body.fields, body.source)
    s.commit()
    state = brief_state(svc, s, brand, snapshot=True)
    return ok({"version": version, "eligible": state.eligibility.eligible},
              progress=state.progress)
