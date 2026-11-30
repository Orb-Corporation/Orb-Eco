import ssl
from unittest.mock import patch

from eco.config import Settings
from eco.services.mail import SmtpMailer


def test_smtp_recovery_uses_certificate_verified_tls():
    settings = Settings(
        _env_file=None,
        smtp_host="smtp.example.org",
        smtp_port=587,
        smtp_user="eco",
        smtp_password="secret",
        smtp_from="no-reply@example.org",
    )
    with patch("eco.services.mail.smtplib.SMTP") as smtp_factory:
        smtp = smtp_factory.return_value.__enter__.return_value
        SmtpMailer(settings).send_recovery("user@example.org", "https://eco.example.org/#/reset")
        smtp.starttls.assert_called_once()
        context = smtp.starttls.call_args.kwargs["context"]
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname is True
        smtp.login.assert_called_once_with("eco", "secret")
        smtp.send_message.assert_called_once()
