"""Opt-in weekly learning summaries sent only from background workers."""

import asyncio
import datetime as dt
import smtplib
import ssl
from email.message import EmailMessage

from sqlalchemy import func, select

from app.core.config import settings
from app.integrations.email import EmailProvider
from app.modules.learning.journey_models import LearningCompletion, WeeklyReminderDelivery
from app.modules.users.models import StudentProfile, User


class SMTPReminderProvider(EmailProvider):
    async def send_email(self, to_email, subject, html_content, text_content=None):
        def send():
            message = EmailMessage()
            message["From"] = settings.SMTP_FROM
            message["To"] = to_email
            message["Subject"] = subject
            message.set_content(text_content or "Retrouvez votre plan dans votre espace étudiant.")
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as client:
                client.starttls(context=ssl.create_default_context())
                if settings.SMTP_USER:
                    client.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                client.send_message(message)
            return True

        return await asyncio.to_thread(send)


async def send_weekly_summary(db, user, provider):
    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if (
        not profile
        or not user.is_verified
        or not user.is_active
        or (profile.learning_preferences or {}).get("email_reminders") is not True
    ):
        return False
    await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    today = dt.datetime.now(dt.UTC).date()
    week = today - dt.timedelta(days=today.weekday())
    delivery = await db.scalar(
        select(WeeklyReminderDelivery).where(
            WeeklyReminderDelivery.user_id == user.id, WeeklyReminderDelivery.week_start == week
        )
    )
    if delivery and delivery.status == "sent":
        return False
    if delivery is None:
        delivery = WeeklyReminderDelivery(user_id=user.id, week_start=week)
        db.add(delivery)
        await db.flush()
    count = (
        await db.scalar(
            select(func.count())
            .select_from(LearningCompletion)
            .where(
                LearningCompletion.user_id == user.id,
                LearningCompletion.source_type != "feedback",
                LearningCompletion.created_at >= dt.datetime.now(dt.UTC) - dt.timedelta(days=7),
            )
        )
        or 0
    )
    text = f"Vous avez terminé {count} activités cette semaine. Retrouvez votre prochaine étape dans votre espace étudiant. Vous pouvez désactiver ces rappels dans vos préférences de parcours."
    if await provider.send_email(user.email, "Votre semaine de pratique du français", "", text):
        delivery.status = "sent"
        await db.flush()
        return True
    return False
