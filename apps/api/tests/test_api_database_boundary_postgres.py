"""Opt-in acceptance checks for the configured Supabase database boundary.

Auth fixtures live only inside a rolled-back transaction and send no emails.
Run explicitly with TEF_LIVE_ACCEPTANCE=true; ordinary pytest remains hermetic.
"""

import json
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings

pytestmark = pytest.mark.skipif(
    os.environ.get("TEF_LIVE_ACCEPTANCE") != "true",
    reason="Requires explicit live acceptance opt-in",
)


@pytest.mark.asyncio
async def test_data_api_cannot_access_application_records():
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with engine.connect() as db:
            rows = (
                (
                    await db.execute(
                        text("""
                SELECT c.relname,c.relrowsecurity,
                    has_table_privilege('anon',c.oid,'SELECT') AS anon_read,
                    has_table_privilege('authenticated',c.oid,'SELECT') AS authenticated_read
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relname IN
                    ('users','auth_refresh_sessions','attempts','credit_grants','study_plans','learning_practice_sessions')
            """)
                    )
                )
                .mappings()
                .all()
            )
            assert len(rows) == 6
            assert all(
                row["relrowsecurity"] and not row["anon_read"] and not row["authenticated_read"]
                for row in rows
            )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_user_metadata_cannot_create_an_administrator():
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with engine.connect() as db:
            transaction = await db.begin()
            try:
                for trusted, expected in [(False, "STUDENT"), (True, "ADMIN")]:
                    identity = uuid.uuid4()
                    await db.execute(
                        text("""
                        INSERT INTO auth.users
                            (id,email,aud,role,raw_user_meta_data,raw_app_meta_data,created_at,updated_at)
                        VALUES
                            (:id,:email,'authenticated','authenticated',CAST(:user_metadata AS jsonb),CAST(:app_metadata AS jsonb),now(),now())
                    """),
                        {
                            "id": identity,
                            "email": f"boundary-{identity.hex}@example.invalid",
                            "user_metadata": json.dumps({"role": "ADMIN"}),
                            "app_metadata": json.dumps({"role": "ADMIN"} if trusted else {}),
                        },
                    )
                    actual = await db.scalar(
                        text("SELECT role::text FROM public.users WHERE id=:id"), {"id": identity}
                    )
                    assert actual == expected
                assert await db.scalar(
                    text(
                        "SELECT NOT has_function_privilege('anon','public.handle_new_auth_user()','EXECUTE')"
                    )
                )
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
