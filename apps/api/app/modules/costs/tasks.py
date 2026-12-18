"""Small, bounded scheduled jobs. No user content leaves the application."""

import datetime as dt
import re
import time
from decimal import Decimal
from pathlib import Path
from string import Template

import httpx
import jwt
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.config import settings
from app.modules.costs.models import Control, Entry
from app.modules.costs.models import ProviderAttempt as A
from app.modules.costs.models import Receipt as R
from app.modules.costs.policy import release
from app.modules.costs.reports import totals
from app.modules.users.models import User, UserRole


class Credentials(BaseModel):
    client_email: str
    private_key: str


async def fetch_billing(today):
    table = settings.GOOGLE_BILLING_TABLE or ""
    project = settings.GOOGLE_TEF_PROJECT
    skus = settings.GOOGLE_BILLING_SKUS
    if not (
        project
        and skus
        and settings.GOOGLE_BILLING_CREDENTIALS
        and re.fullmatch(r"[a-z0-9-]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_-]+", table)
    ):
        raise ValueError("Billing export configuration incomplete")
    credentials = Credentials.model_validate_json(
        Path(settings.GOOGLE_BILLING_CREDENTIALS).read_text()
    )
    oauth_endpoint = "https://oauth2.googleapis.com/token"
    now = int(time.time())
    assertion = jwt.encode(
        {
            "iss": credentials.client_email,
            "aud": oauth_endpoint,
            "iat": now,
            "exp": now + 600,
            "scope": "https://www.googleapis.com/auth/bigquery",
        },
        credentials.private_key,
        algorithm="RS256",
    )
    # BigQuery accepts parameters for values only. The table is a validated configuration identifier.
    query = Template("""SELECT DATE(usage_start_time) AS day,
        SUM(CAST(cost AS NUMERIC)+IFNULL((SELECT SUM(CAST(c.amount AS NUMERIC)) FROM UNNEST(credits) c),0)) AS net, currency
        FROM `${table}` WHERE project.id=@project AND sku.id IN UNNEST(@skus)
        AND usage_start_time>=TIMESTAMP(@since) AND usage_start_time<TIMESTAMP(@until)
        AND cost_type != 'tax' GROUP BY day,currency ORDER BY day""").substitute(table=table)

    def param(name, value):
        return {
            "name": name,
            "parameterType": {"type": "STRING"},
            "parameterValue": {"value": value},
        }

    params = [
        param("project", project),
        param("since", (today - dt.timedelta(days=62)).isoformat()),
        param("until", today.isoformat()),
        {
            "name": "skus",
            "parameterType": {"type": "ARRAY", "arrayType": {"type": "STRING"}},
            "parameterValue": {"arrayValues": [{"value": sku} for sku in skus]},
        },
    ]
    async with httpx.AsyncClient(timeout=35) as client:
        response = await client.post(
            oauth_endpoint,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        response.raise_for_status()
        token = response.json()["access_token"]
        response = await client.post(
            f"https://bigquery.googleapis.com/bigquery/v2/projects/{table.split('.')[0]}/queries",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "query": query,
                "queryParameters": params,
                "parameterMode": "NAMED",
                "useLegacySql": False,
                "timeoutMs": 30000,
                "maximumBytesBilled": "1000000000",
            },
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("jobComplete") or result.get("pageToken") or result.get("errors"):
            raise ValueError("Incomplete billing query")
        return [tuple(c["v"] for c in row["f"]) for row in result.get("rows", [])]


async def sync(sessions):
    if not settings.GOOGLE_BILLING_TABLE:
        return
    now = dt.datetime.now(dt.UTC)
    async with sessions() as db:
        previous = await db.get(Control, "billing_sync")
        last = previous.value.get("last") if previous else None
        try:
            rows = await fetch_billing(now.date())
            for day, net, currency in rows:
                if currency != "USD":
                    raise ValueError("Use statement import for non-USD billing")
                key = f"bq.{day}"
                entry = await db.scalar(select(Entry).where(Entry.reference == key))
                if not entry:
                    entry = Entry(
                        reference=key,
                        day=dt.date.fromisoformat(day),
                        label="Gemini · BigQuery",
                        kind="google",
                        source="bigquery",
                        currency="USD",
                        rate=1,
                    )
                    db.add(entry)
                entry.amount = Decimal(net)
            await db.merge(
                Control(key="billing_sync", value={"last": now.isoformat(), "error": False})
            )
            await db.commit()
        except Exception:  # noqa: BLE001 - sanitize provider errors and persist failure
            await db.rollback()
            await db.merge(Control(key="billing_sync", value={"last": last, "error": True}))
            await db.commit()
            raise RuntimeError(
                "Billing import failed. Check credentials, currency and export coverage."
            ) from None


async def monitor(sessions):
    from app.modules.learning.reminders import SMTPReminderProvider
    from app.modules.notifications.service import NotificationService

    now = dt.datetime.now(dt.UTC)
    today = now.date()
    async with sessions() as db:
        await db.merge(Control(key="worker", value={"at": now.isoformat()}))
        await db.commit()
        state = await release(db)
        budget = state["targets"][state["stage"]]
        data = await totals(db, today.replace(day=1), today)
        alerts = {}
        minimum = {"closed_alpha": 2, "invited_beta": 5}.get(state["stage"])
        if minimum and data["balance"] is not None and data["balance"] <= minimum:
            alerts[f"balance:{today}"] = (
                f"Solde prépayé estimé de {minimum} USD ou moins. Vérifiez le compte Google."
            )
        if budget:
            for threshold in [50, 80, 95, 100]:
                if data["spend"] >= budget * threshold / 100:
                    alerts[f"{today:%Y-%m}:{state['stage']}:{threshold}"] = (
                        f"Gemini a atteint {threshold} % de l’objectif mensuel."
                    )
        if now - dt.datetime.fromisoformat(state["started"]) >= dt.timedelta(days=30):
            alerts["review"] = "30 jours de mesure écoulés. Vérifiez les coûts et les objectifs."
        if (
            await db.scalar(
                select(func.count())
                .select_from(R)
                .join(A, A.id == R.attempt_id)
                .where(A.performed_at > now - dt.timedelta(minutes=15), R.outcome == "failed")
            )
        ) >= 3:
            alerts[f"errors:{today}"] = "Au moins trois échecs IA en 15 minutes."

        async def spend(days, until):
            return (
                await db.scalar(
                    select(func.sum(R.usd))
                    .join(A, A.id == R.attempt_id)
                    .where(
                        A.performed_at >= now - dt.timedelta(days=days),
                        A.performed_at < now - dt.timedelta(days=until),
                    )
                )
                or 0
            )

        baseline = await spend(8, 1)
        if baseline and await spend(1, 0) > baseline * 2 / 7:
            alerts[f"spike:{today}"] = (
                "La dépense IA sur 24 h dépasse deux fois la moyenne des sept jours précédents."
            )
        sync_state = await db.get(Control, "billing_sync")
        if sync_state and sync_state.value.get("error"):
            alerts[f"sync:{today}"] = "Import BigQuery en échec."
        await db.merge(Control(key="alerts", value={"items": list(alerts.values())}))
        await db.commit()
        for key, message in alerts.items():
            marker = f"alert:{key}"
            if not await db.get(Control, marker):
                db.add(Control(key=marker, value={"at": now.isoformat()}))
                for uid in await db.scalars(
                    select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
                ):
                    await NotificationService.create_notification(db, uid, "Pilotage TEF", message)
                await db.commit()
            if settings.SMTP_HOST and settings.SMTP_FROM and not key.endswith((":50", ":80")):
                for i, email in enumerate(settings.OPERATIONS_EMAILS):
                    mail = f"mail:{key}:{i}"
                    if not await db.get(Control, mail):
                        await SMTPReminderProvider().send_email(email, "Pilotage TEF", "", message)
                        db.add(Control(key=mail, value={"at": now.isoformat()}))
                        await db.commit()
