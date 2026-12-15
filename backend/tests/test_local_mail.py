"""Exercise the SMTP transport against an ephemeral, non-relaying loopback inbox."""
import socketserver
from email import policy
from email.parser import BytesParser
from threading import Thread

from app.core.config import settings
from app.services.email_service import dispatch_password_reset_email, send_account_message


def test_recovery_and_address_mail(monkeypatch):
    inbox = []

    class Inbox(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(3)
            self.wfile.write(b"220 localhost ready\r\n")
            for line in self.rfile:
                verb = line.partition(b" ")[0].strip().upper()
                if verb == b"QUIT":
                    self.wfile.write(b"221 bye\r\n")
                    return
                if verb == b"DATA":
                    self.wfile.write(b"354 data\r\n")
                    data = bytearray()
                    for row in self.rfile:
                        if row == b".\r\n":
                            break
                        data.extend(row)
                    inbox.append(BytesParser(policy=policy.default).parsebytes(data))
                self.wfile.write(b"250 ok\r\n")

    with socketserver.TCPServer(("127.0.0.1", 0), Inbox) as server:
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", server.server_address[1])
        monkeypatch.setattr(settings, "SMTP_USE_TLS", False)
        monkeypatch.setattr(settings, "SMTP_USER", "")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "app@example.com")
        monkeypatch.setattr(settings, "FRONTEND_URL", "https://study.example.com/")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            dispatch_password_reset_email("member@example.com", "synthetic-reset")
            send_account_message("new@example.com", "synthetic-confirm")
            send_account_message("member@example.com")
        finally:
            server.shutdown()
            thread.join(timeout=3)
    assert [msg["To"] for msg in inbox] == ["member@example.com", "new@example.com", "member@example.com"]
    assert "https://study.example.com/reset-password?token=synthetic-reset" in inbox[0].get_content()
    assert "synthetic-confirm" in inbox[1].get_content()
    assert "synthetic-confirm" not in inbox[2].get_content()
