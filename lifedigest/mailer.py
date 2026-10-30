"""Gmail SMTP delivery.

Uses an app password, not OAuth — same as the existing health digest, because it
is one secret instead of a token-refresh dance, and it works unchanged in GitHub
Actions.

The plain-text alternative part is not decoration: without it, deliverability
suffers noticeably and some clients show a warning. A digest that lands in spam
is a digest nobody reads.
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


class MailError(RuntimeError):
    pass


def _has_images(images):
    if not images:
        return False
    return bool(images.get("cover") or images.get("thumbs"))


def _iter_images(images):
    """Yield (cid, bytes) for the cover then each thumbnail, in a stable order."""
    if not images:
        return
    cover = images.get("cover")
    if cover:
        yield cover
    thumbs = images.get("thumbs") or {}
    for idx in sorted(thumbs):
        yield thumbs[idx]


def _plain_alternative(subject: str, articles: list, issue) -> str:
    lines = [subject, "", issue.cover_line, "-" * len(issue.cover_line), "",
             issue.standfirst, ""]
    for i, a in enumerate(articles, 1):
        lines.append(f"{i:02d}. {a.korean_title or a.title}")
        lines.append(f"    {a.digest_note}")
        lines.append(f"    {a.source_name} — {a.link}")
        lines.append("")
    lines.append("LIFE & — Weekend Papers")
    return "\n".join(lines)


def send(html: str, subject: str, articles: list, issue,
         mail_id: str | None = None, mail_pass: str | None = None,
         mail_to: str | None = None, sender_name: str = "LIFE &",
         images: dict | None = None) -> None:
    mail_id = mail_id or os.environ.get("MAIL_ID", "")
    mail_pass = mail_pass or os.environ.get("MAIL_PASS", "")
    mail_to = mail_to or os.environ.get("MAIL_TO", "")

    missing = [n for n, v in (("MAIL_ID", mail_id), ("MAIL_PASS", mail_pass),
                              ("MAIL_TO", mail_to)) if not v]
    if missing:
        raise MailError(f"메일 설정이 없습니다: {', '.join(missing)}")

    # Message structure:
    #
    #   multipart/related            <- required for cid: image references
    #     multipart/alternative      <- plain + html bodies
    #       text/plain
    #       text/html
    #     image/jpeg  (Content-ID: <cover-...@life-and>)
    #
    # It MUST be `related` at the top. A plain `alternative` has nowhere to
    # put the images, so cid: references resolve to nothing and every client
    # shows a broken-image placeholder. This is the most common way embedded
    # email images fail.
    has_img = _has_images(images)
    # Root is always alternative. The related part nests inside it (see below),
    # so the plain and HTML bodies remain the two alternatives of one message.
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = formataddr((sender_name, mail_id))
    msg["To"] = mail_to
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="lifeand.local")

    # order matters: plain first, rich last (clients pick the last they can render)
    if has_img:
        # Structure matters more than it looks. Two wrong shapes both produce
        # the same symptom in Gmail: the image appears as a paperclip
        # attachment instead of inline where <img src="cid:..."> sits.
        #
        #   A) multipart/related as the ROOT, images as its children
        #      -> Gmail treats the siblings of multipart/alternative as
        #         attachments, not as body resources.
        #   B) images attached but with a `filename` on Content-Disposition
        #      -> Gmail shows a file chip even when `inline`.
        #
        # The shape that works: a multipart/alternative body that itself holds
        # the images in a nested multipart/related. The images are then
        # demonstrably part of the HTML alternative, and Gmail renders them
        # inline.
        related = MIMEMultipart("related")
        alt = MIMEMultipart("alternative")

        alt.attach(MIMEText(_plain_alternative(subject, articles, issue), "plain", "utf-8"))
        related.attach(MIMEText(html, "html", "utf-8"))

        for cid, data in _iter_images(images):
            part = MIMEImage(data, _subtype="jpeg")
            # Content-ID without angle brackets here; add_header adds them.
            part.add_header("Content-ID", f"<{cid}>")
            # inline + NO filename: a filename is what makes a client draw a
            # file chip instead of placing the image in the body.
            part.add_header("Content-Disposition", "inline")
            related.attach(part)

        alt.attach(related)
        msg.attach(alt)
    else:
        msg.attach(MIMEText(_plain_alternative(subject, articles, issue), "plain", "utf-8"))
        msg.attach(MIMEText(html, "html", "utf-8"))

    recipients = [r.strip() for r in mail_to.split(",") if r.strip()]
    context = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=30) as server:
            server.login(mail_id, mail_pass)
            server.sendmail(mail_id, recipients, msg.as_string())
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError(
            "Gmail 인증 실패. 앱 비밀번호를 사용했는지 확인하세요 "
            "(일반 비밀번호는 동작하지 않습니다)."
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"메일 발송 실패: {exc}") from exc
