"""Eco Store: catalog browsing, details, reviews and developer submissions."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from eco.api import schemas as s
from eco.api.common import get_published_app, rating_map, state_map, to_app_out
from eco.api.deps import current_user, optional_user, require_admin
from eco.core.manifest import AppManifest, ManifestError, Source
from eco.db import get_db
from eco.models import AppRow, AppTag, Review, Submission, User, UserApp, utcnow
from eco.services.catalog import row_to_manifest, upsert_manifest
from eco.services.catalog_files import CatalogError, validate_manifest_graph
from eco.security.ratelimit import FailureLimiter

router = APIRouter(prefix="/api", tags=["store"])
MAX_PENDING_SUBMISSIONS_PER_USER = 5
MAX_SUBMISSION_BYTES = 64 * 1024
submission_limiter = FailureLimiter(max_failures=10, window_seconds=3600)


def _validate_submission_graph(db: Session, manifest: AppManifest) -> None:
    published = db.scalars(select(AppRow).where(AppRow.published.is_(True))).all()
    try:
        validate_manifest_graph([row_to_manifest(row) for row in published] + [manifest])
    except CatalogError as exc:
        raise HTTPException(422, str(exc))


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _tagged(kind: str, value: str):
    return AppRow.id.in_(select(AppTag.app_id).where(AppTag.kind == kind, AppTag.value == value.lower()))


@router.get("/store/apps", response_model=s.AppPage)
def list_apps(q: str | None = Query(None, max_length=100), source: str | None = None,
              availability: str | None = None, category: str | None = None,
              audience: str | None = None, capability: str | None = None,
              verified: bool | None = None, sort: str = Query("name", pattern="^(name|rating)$"),
              limit: int = Query(24, ge=1, le=100), offset: int = Query(0, ge=0),
              user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    stmt = select(AppRow).where(AppRow.published.is_(True))
    if q:
        like = _like(q.strip())
        stmt = stmt.where(or_(AppRow.name.ilike(like, escape="\\"), AppRow.summary.ilike(like, escape="\\"),
                              AppRow.publisher.ilike(like, escape="\\")))
    if source:
        stmt = stmt.where(AppRow.source == source)
    if availability:
        stmt = stmt.where(AppRow.availability == availability)
    if verified is not None:
        stmt = stmt.where(AppRow.verified.is_(verified))
    for kind, value in (("category", category), ("audience", audience), ("capability", capability)):
        if value:
            stmt = stmt.where(_tagged(kind, value))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if sort == "rating":
        avg = select(Review.app_id, func.avg(Review.rating).label("avg")).group_by(Review.app_id).subquery()
        stmt = stmt.outerjoin(avg, avg.c.app_id == AppRow.id).order_by(avg.c.avg.desc().nulls_last(), AppRow.name)
    else:
        stmt = stmt.order_by(AppRow.name)
    rows = db.scalars(stmt.limit(limit).offset(offset)).all()
    ids = [r.id for r in rows]
    ratings, states = rating_map(db, ids), state_map(db, user.id if user else None, ids)
    return s.AppPage(items=[to_app_out(r, ratings, states) for r in rows], total=total)


@router.get("/store/facets", response_model=s.Facets)
def facets(db: Session = Depends(get_db)):
    published = select(AppRow.id).where(AppRow.published.is_(True))

    def tags(kind: str) -> dict[str, int]:
        rows = db.execute(select(AppTag.value, func.count()).where(AppTag.kind == kind, AppTag.app_id.in_(published))
                          .group_by(AppTag.value).order_by(AppTag.value)).all()
        return {v: n for v, n in rows}

    def column(col) -> dict[str, int]:
        rows = db.execute(select(col, func.count()).where(AppRow.published.is_(True)).group_by(col)).all()
        return {v: n for v, n in rows}

    return s.Facets(categories=tags("category"), audiences=tags("audience"), capabilities=tags("capability"),
                    sources=column(AppRow.source), availability=column(AppRow.availability))


@router.get("/store/apps/{app_id}", response_model=s.AppOut)
def app_detail(app_id: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    app = get_published_app(db, app_id)
    return to_app_out(app, rating_map(db, [app.id]), state_map(db, user.id if user else None, [app.id]))


@router.get("/store/apps/{app_id}/reviews", response_model=list[s.ReviewOut])
def list_reviews(app_id: str, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                 db: Session = Depends(get_db)):
    get_published_app(db, app_id)
    rows = db.execute(select(Review, User.username).join(User, User.id == Review.user_id)
                      .where(Review.app_id == app_id).order_by(Review.created_at.desc())
                      .limit(limit).offset(offset)).all()
    return [s.ReviewOut(id=r.id, username=name, rating=r.rating, body=r.body, created_at=r.created_at)
            for r, name in rows]


@router.put("/store/apps/{app_id}/reviews", response_model=s.ReviewOut)
def upsert_review(app_id: str, body: s.ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_published_app(db, app_id)
    if db.get(UserApp, (user.id, app_id)) is None:
        raise HTTPException(403, "Add the application to your workspace before reviewing it.")
    review = db.scalar(select(Review).where(Review.app_id == app_id, Review.user_id == user.id))
    if review is None:
        review = Review(app_id=app_id, user_id=user.id, rating=body.rating, body=body.body)
        db.add(review)
    else:
        review.rating, review.body = body.rating, body.body
    db.commit()
    return s.ReviewOut(id=review.id, username=user.username, rating=review.rating,
                       body=review.body, created_at=review.created_at)


# ---- Developer submissions ----------------------------------------------------

@router.post("/submissions", response_model=s.SubmissionOut, status_code=201)
def submit(body: s.SubmissionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    payload_size = len(json.dumps(body.manifest, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if payload_size > MAX_SUBMISSION_BYTES:
        raise HTTPException(413, "Application manifests must be 64 KiB or smaller.")
    user_key = str(user.id)
    if submission_limiter.is_blocked(user_key):
        raise HTTPException(429, "You have submitted too many applications recently. Try again later.")
    submission_limiter.record_failure(user_key)
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    pending_count = db.scalar(select(func.count()).select_from(Submission).where(
        Submission.user_id == user.id, Submission.status == "pending")) or 0
    if pending_count >= MAX_PENDING_SUBMISSIONS_PER_USER:
        raise HTTPException(429, "You already have five applications waiting for review.")

    incoming = dict(body.manifest, source=Source.COMMUNITY.value, verified=False)
    try:
        manifest = AppManifest.from_dict(incoming)
    except ManifestError as exc:
        raise HTTPException(422, str(exc))
    if db.get(AppRow, manifest.id):
        raise HTTPException(409, "An application with that id already exists.")
    _validate_submission_graph(db, manifest)
    # Discard unknown fields and persist only the validated manifest contract.
    sub = Submission(user_id=user.id, manifest=manifest.to_dict())
    db.add(sub)
    db.commit()
    return s.SubmissionOut(id=sub.id, app_id=manifest.id, status=sub.status, note="", created_at=sub.created_at)


@router.get("/submissions", response_model=list[s.SubmissionOut])
def my_submissions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Submission).where(Submission.user_id == user.id).order_by(Submission.id.desc())).all()
    return [s.SubmissionOut(id=r.id, app_id=r.manifest.get("id", ""), status=r.status, note=r.note,
                            created_at=r.created_at) for r in rows]


@router.get("/admin/submissions", response_model=list[s.AdminSubmissionOut])
def pending_submissions(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Submission, User.username)
                      .join(User, User.id == Submission.user_id)
                      .where(Submission.status == "pending")
                      .order_by(Submission.created_at, Submission.id)).all()
    return [s.AdminSubmissionOut(
        id=sub.id, app_id=sub.manifest.get("id", ""), status=sub.status,
        note=sub.note, created_at=sub.created_at, submitted_by=username,
        manifest=sub.manifest
    ) for sub, username in rows]


@router.post("/admin/submissions/{submission_id}/review", response_model=s.SubmissionOut)
def review_submission(submission_id: int, body: s.SubmissionReviewIn, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    sub = db.scalar(select(Submission).where(Submission.id == submission_id).with_for_update())
    if sub is None or sub.status != "pending":
        raise HTTPException(404, "No pending submission with that id.")
    app_id = sub.manifest.get("id", "") if isinstance(sub.manifest, dict) else ""
    if body.decision == "approve":
        try:
            manifest = AppManifest.from_dict(sub.manifest)
        except ManifestError as exc:
            raise HTTPException(422, f"Submission manifest is no longer valid: {exc}")
        if db.get(AppRow, manifest.id):
            raise HTTPException(409, "An application with that id already exists.")
        _validate_submission_graph(db, manifest)
        upsert_manifest(db, manifest, published=True)   # verified stays False until a security review
        app_id = manifest.id
    sub.status = "approved" if body.decision == "approve" else "rejected"
    sub.note, sub.reviewed_by = body.note, admin.id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another submission with this application id was published first.")
    return s.SubmissionOut(id=sub.id, app_id=app_id, status=sub.status, note=sub.note, created_at=sub.created_at)
