from unittest.mock import MagicMock
import app


def test_smtp_notice(monkeypatch):
    for key,value in {"OVR_MAIL_FROM":"notices@example.invalid","OVR_SMTP_HOST":"mail.example.invalid","OVR_SMTP_PORT":"587"}.items():
        monkeypatch.setenv(key,value)
    connection=MagicMock()
    monkeypatch.setattr(app.smtplib,"SMTP",lambda *args,**kwargs:connection)
    body=app.notifications.content("ready","OVR-0042",("المختبر","Laboratory"),app.now(),"https://portal.example.invalid")
    app.deliver_mail("risk@example.invalid","OVR-0042",body)
    client=connection
    client.starttls.assert_called_once()
    message=client.send_message.call_args.args[0]
    assert str(message["To"])=="risk@example.invalid"
    assert "OVR-0042" in str(message["Subject"])
    assert message.get_content().rstrip()==body
    assert "Feedback Review" in body and "In Progress" in body
    assert "Please complete the required procedures and close the report." in body
