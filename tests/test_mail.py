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


def test_smtp_verification_uses_implicit_tls_without_starttls():
    settings = Settings(
        _env_file=None,
        smtp_host="smtp.example.org",
        smtp_port=465,
        smtp_use_ssl=True,
        smtp_from="no-reply@example.org",
    )
    with patch("eco.services.mail.smtplib.SMTP_SSL") as smtp_factory:
        smtp = smtp_factory.return_value.__enter__.return_value
        SmtpMailer(settings).send_verification(
            "user@example.org", "https://eco.example.org/#/verify-email?token=abc"
        )
        smtp_factory.assert_called_once()
        context = smtp_factory.call_args.kwargs["context"]
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname is True
        smtp.starttls.assert_not_called()
        smtp.send_message.assert_called_once()
        message = smtp.send_message.call_args.args[0]
        assert "Use this link within 24 hours" in message.get_content()
        assert "https://eco.example.org/" in message.get_content()


def test_smtp_starttls_recovery_email_has_real_line_breaks():
    settings = Settings(
        _env_file=None,
        smtp_host="smtp.example.org",
        smtp_port=587,
        smtp_from="no-reply@example.org",
    )
    with patch("eco.services.mail.smtplib.SMTP") as smtp_factory:
        smtp = smtp_factory.return_value.__enter__.return_value
        SmtpMailer(settings).send_recovery("user@example.org", "https://eco.example.org/reset")
        content = smtp.send_message.call_args.args[0].get_content()
        assert "\\\\n" not in content
        assert "\\n\\n" in content


def test_smtp_credentials_must_be_configured_as_a_pair():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="configured together"):
        Settings(_env_file=None, smtp_host="smtp.example.org", smtp_user="eco")


def test_smtp_credentials_require_a_host():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="SMTP_HOST is required"):
        Settings(_env_file=None, smtp_user="eco", smtp_password="secret")


def test_smtp_port_must_be_valid():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(_env_file=None, smtp_port=70000)
