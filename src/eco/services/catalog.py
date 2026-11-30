"""Catalog persistence: sync manifests into the database and read them back."""
from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from eco.core.manifest import AppManifest, Availability, Source
from eco.models import AppRow, AppTag

TAG_KINDS = (("category", "categories"), ("audience", "audiences"), ("capability", "capabilities"))


def upsert_manifest(db: Session, m: AppManifest, published: bool = True) -> AppRow:
    row = db.get(AppRow, m.id) or AppRow(id=m.id)
    row.name, row.version = m.name, m.version
    row.source, row.availability = m.source.value, m.availability.value
    row.summary, row.publisher = m.summary, m.publisher
    row.categories, row.audiences, row.capabilities = list(m.categories), list(m.audiences), list(m.capabilities)
    row.permissions, row.dependencies = list(m.permissions), list(m.dependencies)
    row.min_eco_api = m.min_eco_api
    row.repository_url, row.website_url, row.launch_url = m.repository_url, m.website_url, m.launch_url
    row.verified, row.published = m.verified, published
    db.add(row)
    db.flush()
    db.execute(delete(AppTag).where(AppTag.app_id == m.id))
    for kind, attr in TAG_KINDS:
        for value in getattr(m, attr):
            db.add(AppTag(app_id=m.id, kind=kind, value=value))
    return row


def sync_catalog(db: Session, manifests: list[AppManifest]) -> int:
    """Upsert file-based (non-community) manifests. Community apps arrive only
    through reviewed submissions, never through this file sync."""
    count = 0
    for m in manifests:
        if m.source is Source.COMMUNITY:
            continue
        upsert_manifest(db, m)
        count += 1
    db.commit()
    return count


def row_to_manifest(row: AppRow) -> AppManifest:
    return AppManifest(
        id=row.id, name=row.name, version=row.version, source=Source(row.source),
        availability=Availability(row.availability), summary=row.summary, publisher=row.publisher,
        categories=tuple(row.categories or ()), audiences=tuple(row.audiences or ()),
        capabilities=tuple(row.capabilities or ()), permissions=tuple(row.permissions or ()),
        dependencies=tuple(row.dependencies or ()), min_eco_api=row.min_eco_api,
        repository_url=row.repository_url, website_url=row.website_url,
        launch_url=row.launch_url, verified=row.verified,
    )
