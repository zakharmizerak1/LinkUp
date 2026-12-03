"""Надсилання листів (FR-004, FR-006): тестовий SMTP локально, налаштовуваний SMTP у production.

Бекенди (`LINKUP_MAIL_BACKEND`):
    smtp     — справжній SMTP. Локально це Mailpit із compose.yaml (без автентифікації, лише внутрішня мережа);
               у production — сервер провайдера з `LINKUP_SMTP_SECURITY=starttls|ssl`.
    console  — лише для розробки: лист пишеться в журнал процесу разом із посиланням.
    memory   — для тестів: листи накопичуються в `OUTBOX`.

У production за замовчуванням `smtp`; застосунок не стартує без `LINKUP_SMTP_HOST` і `LINKUP_PUBLIC_URL`,
а `console`/`memory` заборонені — посилання з токенами не потрапляють у журнали.

Листи відправляються у фоновій задачі після відповіді (BackgroundTasks), тож час відповіді не залежить
від того, чи існує адреса, а збій SMTP не ламає запит. У журнал пишеться лише тип листа й факт помилки:
без адреси, теми чи посилання.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

from . import security

log = logging.getLogger("linkup.mail")

BACKEND = os.getenv("LINKUP_MAIL_BACKEND", "").strip().lower() or ("smtp" if security.PRODUCTION else "console")
if BACKEND not in {"smtp", "console", "memory"}:
    raise RuntimeError("LINKUP_MAIL_BACKEND must be smtp, console or memory")
if security.PRODUCTION and BACKEND != "smtp":
    raise RuntimeError("Production requires LINKUP_MAIL_BACKEND=smtp: links with tokens must not reach logs")

SMTP_HOST = os.getenv("LINKUP_SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("LINKUP_SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("LINKUP_SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("LINKUP_SMTP_PASSWORD", "")
SMTP_SECURITY = os.getenv("LINKUP_SMTP_SECURITY", "starttls").strip().lower()
SMTP_TIMEOUT = 10
MAIL_FROM = os.getenv("LINKUP_MAIL_FROM", "LinkUp <no-reply@linkup.local>")
PUBLIC_URL = os.getenv("LINKUP_PUBLIC_URL", "").strip().rstrip("/")

if SMTP_SECURITY not in {"starttls", "ssl", "none"}:
    raise RuntimeError("LINKUP_SMTP_SECURITY must be starttls, ssl or none")
if BACKEND == "smtp" and not SMTP_HOST:
    raise RuntimeError("LINKUP_SMTP_HOST is required for LINKUP_MAIL_BACKEND=smtp")
if security.PRODUCTION and not PUBLIC_URL:
    # Посилання в листах не будуються з заголовка Host: інакше підроблений Host веде токен на чужий сайт.
    raise RuntimeError("LINKUP_PUBLIC_URL is required in production")


@dataclass(frozen=True)
class Mail:
    to: str
    kind: str
    subject: str
    text: str
    html: str


OUTBOX: list[Mail] = []


def public_url(request_base: str) -> str:
    """База посилань: налаштована адреса, у розробці — адреса запиту."""
    return PUBLIC_URL or request_base.rstrip("/")


def _message(mail: Mail) -> EmailMessage:
    message = EmailMessage()
    message["From"] = MAIL_FROM
    message["To"] = formataddr(("", mail.to))
    message["Subject"] = mail.subject
    message["Message-ID"] = make_msgid(domain="linkup.local")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(mail.text)
    message.add_alternative(mail.html, subtype="html")
    return message


def deliver(mail: Mail) -> None:
    """Виконується у фоновій задачі. Ніколи не кидає виняток назовні."""
    try:
        if BACKEND == "memory":
            OUTBOX.append(mail)
        elif BACKEND == "console":
            log.warning("DEV MAIL [%s] to %s\n%s", mail.kind, mail.to, mail.text)
        else:
            message = _message(mail)
            if SMTP_SECURITY == "ssl":
                client = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT,
                                          context=ssl.create_default_context())
            else:
                client = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT)
            with client:
                if SMTP_SECURITY == "starttls":
                    client.starttls(context=ssl.create_default_context())
                if SMTP_USERNAME:
                    client.login(SMTP_USERNAME, SMTP_PASSWORD)
                client.send_message(message)
    except Exception as error:  # noqa: BLE001 — збій пошти не повинен ламати запит
        log.error("Mail delivery failed: kind=%s error=%s", mail.kind, type(error).__name__)


# --- Шаблони -------------------------------------------------------------------------------------

def _layout(title: str, paragraphs: list[str], action: tuple[str, str] | None, footer: str) -> str:
    body = "".join(f"<p style=\"margin:0 0 14px\">{p}</p>" for p in paragraphs)
    button = ""
    if action:
        label, url = action
        button = (f"<p style=\"margin:22px 0\"><a href=\"{escape(url)}\" style=\"background:#b5482a;color:#ffffff;"
                  f"padding:12px 20px;border-radius:8px;text-decoration:none;display:inline-block\">{escape(label)}</a></p>"
                  f"<p style=\"margin:0 0 14px;font-size:13px;color:#5b6470\">Якщо кнопка не працює, скопіюй адресу в браузер:<br>"
                  f"<span style=\"word-break:break-all\">{escape(url)}</span></p>")
    return ("<!doctype html><html lang=\"uk\"><body style=\"margin:0;background:#f4f5f7;font-family:Arial,sans-serif;color:#1d232b\">"
            "<div style=\"max-width:520px;margin:0 auto;padding:28px 20px\">"
            "<p style=\"font-weight:bold;font-size:18px;margin:0 0 20px\">LinkUp</p>"
            f"<h1 style=\"font-size:20px;margin:0 0 16px\">{escape(title)}</h1>{body}{button}"
            f"<p style=\"margin:24px 0 0;font-size:13px;color:#5b6470\">{footer}</p></div></body></html>")


def _greeting(name: str | None) -> str:
    return f"Привіт, {name}!" if name else "Привіт!"


def verification_mail(to: str, name: str, url: str, hours: int) -> Mail:
    text = (f"{_greeting(name)}\n\nПідтверди адресу, щоб завершити реєстрацію в LinkUp:\n{url}\n\n"
            f"Посилання одноразове й діє {hours} год.\n"
            "Якщо ти не реєструвався(-лася) в LinkUp, просто проігноруй цей лист: акаунт без підтвердження не активується.")
    html = _layout("Підтверди email", [escape(_greeting(name)), "Підтверди адресу, щоб завершити реєстрацію в LinkUp."],
                   ("Підтвердити email", url),
                   f"Посилання одноразове й діє {hours} год. Якщо ти не реєструвався(-лася) в LinkUp, проігноруй цей лист.")
    return Mail(to, "verify", "LinkUp: підтвердь email", text, html)


def reset_mail(to: str, name: str, url: str, minutes: int) -> Mail:
    text = (f"{_greeting(name)}\n\nМи отримали запит на відновлення пароля в LinkUp. Новий пароль можна встановити тут:\n{url}\n\n"
            f"Посилання одноразове й діє {minutes} хв. Після зміни пароля всі сесії буде завершено.\n"
            "Якщо ти не просив(-ла) відновлення, нічого не роби: поточний пароль залишиться чинним.")
    html = _layout("Відновлення пароля", [escape(_greeting(name)), "Ми отримали запит на відновлення пароля в LinkUp."],
                   ("Встановити новий пароль", url),
                   f"Посилання одноразове й діє {minutes} хв. Якщо ти не просив(-ла) відновлення, нічого не роби.")
    return Mail(to, "reset", "LinkUp: відновлення пароля", text, html)


def account_exists_mail(to: str, name: str, url: str, minutes: int, verified: bool) -> Mail:
    """Хтось зареєструвався з уже наявною адресою. Відповідь API нейтральна, а власник дізнається з листа."""
    if verified:
        lead = "Хтось (можливо, ти) намагався зареєструватися в LinkUp з цією адресою, але акаунт уже існує."
        hint = "Просто увійди зі своїм паролем. Якщо забув(-ла) його, встанови новий за посиланням."
    else:
        lead = "Хтось (можливо, ти) знову зареєструвався в LinkUp з цією адресою, але її ще не підтверджено."
        hint = "Щоб завершити реєстрацію, встанови пароль за посиланням: це водночас підтвердить адресу."
    text = f"{_greeting(name)}\n\n{lead}\n{hint}\n{url}\n\nПосилання одноразове й діє {minutes} хв. Якщо це був не ти, проігноруй лист."
    html = _layout("Акаунт з цією адресою вже існує", [escape(_greeting(name)), lead, hint],
                   ("Встановити пароль", url), f"Посилання одноразове й діє {minutes} хв. Якщо це був не ти, проігноруй лист.")
    return Mail(to, "exists", "LinkUp: спроба реєстрації з твоєю адресою", text, html)


def password_changed_mail(to: str, name: str) -> Mail:
    text = (f"{_greeting(name)}\n\nПароль до LinkUp щойно змінено, усі сесії завершено.\n"
            "Якщо це був не ти, одразу віднови пароль через «Забув пароль?» на сторінці входу.")
    html = _layout("Пароль змінено", [escape(_greeting(name)), "Пароль до LinkUp щойно змінено, усі сесії завершено."],
                   None, "Якщо це був не ти, одразу віднови пароль через «Забув пароль?» на сторінці входу.")
    return Mail(to, "changed", "LinkUp: пароль змінено", text, html)
