"""Opt-in pilot. Read new mail from a dedicated operator-configured mailbox."""
import asyncio
import hashlib
import imaplib
import json
import ssl
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from http.client import HTTPSConnection

from fastapi import HTTPException
from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import BusinessInquiry, BusinessPlan
from app.db.session import async_session_maker
from app.services.business_plan import enabled


def mail_text(raw):
    if not raw or len(raw) > 524288:
        return None
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        part = msg.get_body(preferencelist=("plain",))
        body = part.get_content().strip() if part else ""
        if not body:
            return None
        text = "\n\n".join(filter(None, [str(msg.get("subject", "")), body])).replace("\x00", "")
        return text if len(text) <= 4000 else text[:3970] + "\n[Nachricht gekürzt]"
    except (ValueError, LookupError, TypeError, RecursionError, UnicodeError):
        return None


def read_mail(settings, mailbox=None, cursor=None, limit=0):
    with imaplib.IMAP4_SSL(settings.business_imap_host, 993, timeout=8,
                          ssl_context=ssl.create_default_context()) as client:
        client.login(settings.business_imap_user, settings.business_imap_password)
        if client.select("INBOX", readonly=True)[0] != "OK":
            raise ValueError("INBOX")
        validity = int(client.response("UIDVALIDITY")[1][0])
        latest = int(client.response("UIDNEXT")[1][0]) - 1
        key = hashlib.sha256(json.dumps([settings.business_imap_host,
                                        settings.business_imap_user, validity]).encode()).hexdigest()
        if cursor is None:
            return key, latest, []
        if key != mailbox or latest < cursor:
            raise ValueError("Mailbox changed")
        messages = []
        if latest == cursor or limit <= 0:
            return key, cursor, messages
        end = min(latest, cursor + 100)
        status, ids = client.uid("SEARCH", None, "UID", f"{cursor + 1}:{end}")
        if status != "OK":
            raise ValueError("SEARCH")
        for uid in sorted(map(int, ids[0].split()))[:min(5, limit)]:
            if not cursor < uid <= end:
                raise ValueError("UID")
            status, data = client.uid("FETCH", str(uid), "(BODY.PEEK[]<0.524289>)")
            if status != "OK":
                raise ValueError("FETCH")
            raw = next((item[1] for item in data if isinstance(item, tuple)), None)
            text = mail_text(raw)
            if text:
                messages.append(text)
            cursor = uid
        if len(ids[0].split()) <= min(5, limit):
            cursor = end
        return key, cursor, messages


async def initial_cursor(settings):
    try:
        if not await asyncio.to_thread(telegram, settings, "getChat", {}):
            raise HTTPException(503, "Telegram nicht erreichbar")
        key, uid, _ = await asyncio.wait_for(asyncio.to_thread(read_mail, settings), 20)
        return key, uid
    except Exception:
        raise HTTPException(503, "Postfach oder Telegram nicht erreichbar") from None


def telegram(settings, method, fields):
    client = HTTPSConnection("api.telegram.org", timeout=8)
    try:
        client.request("POST", "/bot" + settings.business_telegram_token + "/" + method,
                       json.dumps({"chat_id": settings.business_telegram_chat, **fields}),
                       {"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status == 200 and json.loads(response.read()).get("ok") is True
    finally:
        client.close()


def notify(settings, text):
    return telegram(settings, "sendMessage", {"text": text, "disable_web_page_preview": True})


async def business_tick():
    settings = get_settings()
    org = settings.business_pilot_org
    if not enabled(settings, org):
        return {"state": "disabled"}
    try:
        async with async_session_maker.begin() as db:
            plan = await db.scalar(select(BusinessPlan).where(
                BusinessPlan.org_id == org, BusinessPlan.state == "active",
                BusinessPlan.expires_at > datetime.now(UTC)).with_for_update(skip_locked=True))
            if not plan:
                return {"state": "inactive"}
            try:
                _, cursor, messages = await asyncio.wait_for(asyncio.to_thread(
                    read_mail, settings, plan.mailbox, plan.cursor_uid, 50 - plan.imported), 25)
                plan.cursor_uid = cursor
                for text in messages:
                    db.add(BusinessInquiry(org_id=org, message=text, source="imap"))
                plan.imported += len(messages)
                state = "ok"
            except (OSError, ValueError, TypeError, IndexError, imaplib.IMAP4.error):
                state = "mail_unavailable"
            await db.flush()
            now = datetime.now(UTC)
            base = select(func.count()).select_from(BusinessInquiry).where(BusinessInquiry.org_id == org)
            overdue = await db.scalar(base.where(BusinessInquiry.approved_by.is_(None),
                                                   BusinessInquiry.created_at < now - timedelta(days=1)))
            upcoming = await db.scalar(base.where(BusinessInquiry.appointment > now,
                                                    BusinessInquiry.appointment <= now + timedelta(hours=24)))
            key = f"{now.date()}:{plan.imported}:{overdue}:{upcoming}:{state}"
            last_count = (plan.notice_key or ":0").split(":")[1]
            new_mail = plan.imported > 0 and last_count != str(plan.imported)
            if plan.notice_key != key and (overdue or upcoming or state != "ok" or new_mail):
                body = (f"ANCAP Business · Import {plan.imported}/50 · Offen über 24 Std.: {overdue} · "
                        f"Termine in 24 Std.: {upcoming}\nhttps://ancap.cloud/business/anfragen")
                if state != "ok":
                    body += "\nPostfach prüfen."
                try:
                    if not await asyncio.to_thread(notify, settings, body):
                        return {"state": "telegram_unavailable"}
                except Exception:
                    return {"state": "telegram_unavailable"}
            plan.notice_key = key
            return {"state": state}
    except Exception:
        # Never expose credentials, mail contents or notification URLs in tick results.
        return {"state": "unavailable"}
