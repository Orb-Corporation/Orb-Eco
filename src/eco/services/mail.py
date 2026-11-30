"""Transactional account mail. Eco is not an email provider: it sends
verification and recovery messages through an SMTP server you configure."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from eco.config import Settings

log = logging.getLogger("eco.mail")


class Mailer(Protocol):
    def send_recovery(self, to: str, link: str) -> None: ...
    def send_verification(self, to: str, link: str) -> None: ...


class SmtpMailer:
    def __init__(self, s: Settings):
        self.s = s

    def _send(self, msg: EmailMessage) -> None:
        context = ssl.create_default_context()
        if self.s.smtp_use_ssl:
            connection = smtplib.SMTP_SSL(
                self.s.smtp_host, self.s.smtp_port, timeout=10, context=context
            )
        else:
            connection = smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=10)
        with connection as smtp:
            if not self.s.smtp_use_ssl:
                smtp.starttls(context=context)
            if self.s.smtp_user:
                smtp.login(self.s.smtp_user, self.s.smtp_password)
            smtp.send_message(msg)

    def send_recovery(self, to: str, link: str) -> None:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = "Reset your Eco ID password", self.s.smtp_from, to
        msg.set_content("Use this link within 30 minutes to choose a new password:\\n\\n"
                        f"{link}\\n\\nIf you did not ask for this, ignore this message.")
        self._send(msg)

    def send_verification(self, to: str, link: str) -> None:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = "Verify your Eco ID email", self.s.smtp_from, to
        msg.set_content("Use this link within 24 hours to verify your email address:\\n\\n"
                        f"{link}\\n\\nIf you did not create this account or request this change, "
                        "you can ignore this message.")
        self._send(msg)


class ConsoleMailer:
    """Development only: prints the link. Never selected in production."""
    def send_recovery(self, to: str, link: str) -> None:
        print(f"[eco dev] password recovery link for {to}: {link}")


    def send_verification(self, to: str, link: str) -> None:
        print(f"[eco dev] email verification link for {to}: {link}")

class NullMailer:
    def send_recovery(self, to: str, link: str) -> None:
        log.warning("Password recovery requested but no SMTP server is configured; nothing was sent.")


    def send_verification(self, to: str, link: str) -> None:
        log.warning("Email verification requested but no SMTP server is configured; nothing was sent.")

def get_mailer(s: Settings) -> Mailer:
    if s.smtp_host:
        return SmtpMailer(s)
    return NullMailer() if s.is_production else ConsoleMailer()
