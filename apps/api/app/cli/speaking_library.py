"""Explicit, transactional oral library import. Never called from startup seeding."""

import argparse
import asyncio
import uuid

from sqlalchemy import select

from app.core.database import async_session_factory
from app.modules.admin.speaking_scenario_models import SpeakingScenario
from app.modules.speaking.library_fr import EDITION, key, resources
from app.modules.speaking.models import SpeakingRevision
from app.modules.speaking.studio import POLICY_ID, active_catalog, latest, project_scene
from app.modules.users.models import User, UserRole

CATALOG_ID = uuid.UUID(int=2)


async def install(db, user, *, activate=False, rollback=False):
    if not user or not user.is_active or user.role != UserRole.ADMIN:
        raise ValueError("Administrator required")
    current = await active_catalog(db)
    if current and current.data["edition"] == EDITION and not rollback:
        return 0
    old_policy = await db.scalar(latest("policy"))
    previous = (
        current.data
        if current
        else {
            "edition": "legacy",
            "practice": [
                str(x)
                for x in (
                    await db.scalars(
                        select(SpeakingScenario.id).where(SpeakingScenario.is_active.is_(True))
                    )
                ).all()
            ],
            "pairs": [
                str(x.item_id)
                for x in await db.scalars(latest("pair").order_by(SpeakingRevision.created_at))
            ],
            "exam": [str(x) for x in await db.scalars(select(SpeakingScenario.id))],
        }
    )
    manifest = {
        "edition": EDITION,
        "previous": previous,
        "policy_before": old_policy.data if old_policy else None,
        "practice": [str(key(f"{s}{i}")) for s in ("a", "b") for i in range(6, 12)]
        + [str(key(f"free{i}")) for i in range(4)],
        "exam": [str(key(f"{s}{i}")) for s in ("a", "b") for i in range(6)],
        "pairs": [str(key(f"pair{i}")) for i in range(6)],
    }
    count = 0
    if rollback:
        if not current or current.data["edition"] != EDITION:
            raise ValueError("No active release to restore")
        manifest = current.data["previous"]
        from app.modules.speaking.studio import Asset

        items = [
            (
                "policy",
                "policy",
                Asset.model_validate(
                    current.data["policy_before"] or {"title": "Politique par défaut"}
                ),
            )
        ]
    else:
        items = list(resources())
    for slug, kind, asset in items:
        item = POLICY_ID if kind == "policy" else key(slug)
        prior = await db.scalar(latest(kind, False).where(SpeakingRevision.item_id == item))
        data = asset.model_dump(mode="json")
        publish = activate or rollback
        if prior and prior.data == data and (prior.published or not publish):
            continue
        if prior and prior.data != data and kind != "policy":
            raise ValueError(f"Locally edited resource {slug}. Review before import.")
        if prior and kind == "policy" and not prior.published and prior.data != data:
            raise ValueError("Review pending policy edits before import.")
        if publish and kind == "scenario":
            await project_scene(db, item, asset, user.id)
        db.add(
            SpeakingRevision(
                kind=kind,
                item_id=item,
                author_id=user.id,
                published=publish,
                version=1 + (prior.version if prior else 0),
                data=data,
            )
        )
        count += 1
    if activate or rollback:
        db.add(
            SpeakingRevision(
                item_id=CATALOG_ID,
                kind="catalog",
                author_id=user.id,
                version=1 + (current.version if current else 0),
                published=True,
                data=manifest,
            )
        )
    await db.flush()
    return count


async def main():
    import app.main  # noqa: F401

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin", required=True, type=uuid.UUID)
    parser.add_argument("action", choices=["draft", "activate", "rollback"])
    args = parser.parse_args()
    async with async_session_factory.begin() as db:
        user = await db.get(User, args.admin, with_for_update=True)
        count = await install(
            db, user, activate=args.action == "activate", rollback=args.action == "rollback"
        )
    print(EDITION, args.action, count)


if __name__ == "__main__":
    asyncio.run(main())
