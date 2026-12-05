"""Forwards mail for the operator's addresses (admin@…) to a private mailbox.

SES receives the message, stores it in the ops bucket under mail/ and invokes this Lambda. The
message is resent from FORWARD_FROM (a verified address of the domain, so SPF, DKIM and DMARC
pass) with Reply-To set to the original sender. The private address is the SSM parameter named
by FORWARD_TO_PARAM, so it is neither in the repository nor on the website.
"""

import os
from email import message_from_bytes
from email.header import decode_header, make_header
from email.message import Message
from email.mime.text import MIMEText
from email.utils import formataddr, getaddresses, parseaddr

# SES refuses to send these as they are (another domain's signature or sender).
DROP_HEADERS = (
    "DKIM-Signature",
    "Return-Path",
    "Sender",
    "Message-ID",
    "Received-SPF",
    "Authentication-Results",
)
MAX_SIZE = 9 * 1024 * 1024  # under SES's limit for one sent message, with room for headers


def rewrite(raw: bytes, forward_from: str, forward_to: str, spam: bool = False) -> bytes:
    """Return the message ready to send from forward_from to forward_to."""
    msg: Message = message_from_bytes(raw)
    original_from = msg.get("From", "")
    name, address = parseaddr(original_from)
    name = str(make_header(decode_header(name))) if name else ""
    for header in DROP_HEADERS:
        del msg[header]
    del msg["From"]
    msg["From"] = formataddr(
        (f"{name or address or 'Neznámý odesílatel'} přes Moje nájemné", forward_from),
        charset="utf-8",
    )
    if not msg.get("Reply-To") and address:
        msg["Reply-To"] = original_from
    if spam:
        subject = msg.get("Subject", "")
        del msg["Subject"]
        msg["Subject"] = f"[SPAM?] {subject}"
    msg["X-Forwarded-To"] = forward_to
    return msg.as_bytes()


def notice(raw_size: int, key: str, original_from: str, subject: str, forward_from: str) -> bytes:
    """A short message instead of a message too large to resend."""
    body = (
        f"Zpráva od {original_from} s předmětem „{subject}“ má {raw_size // 1024} kB\n"
        "a nedá se přeposlat.\n"
        f"Je uložená v provozním bucketu jako {key}.\n"
    )
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"] = formataddr(("Moje nájemné", forward_from))
    msg["Subject"] = f"Nepřeposlaná zpráva: {subject}"
    return msg.as_bytes()


def handler(event, context):  # pragma: no cover - runs in AWS
    import boto3

    s3 = boto3.client("s3")
    ses = boto3.client("ses")
    forward_to = boto3.client("ssm").get_parameter(Name=os.environ["FORWARD_TO_PARAM"])[
        "Parameter"
    ]["Value"]
    forward_from = os.environ["FORWARD_FROM"]
    for record in event["Records"]:
        mail, receipt = record["ses"]["mail"], record["ses"]["receipt"]
        if receipt["virusVerdict"]["status"] == "FAIL":
            print(f"Dropped {mail['messageId']}: virus")
            continue
        key = os.environ["PREFIX"] + mail["messageId"]
        raw = s3.get_object(Bucket=os.environ["BUCKET"], Key=key)["Body"].read()
        if len(raw) > MAX_SIZE:
            headers = message_from_bytes(raw)
            data = notice(
                len(raw), key, headers.get("From", ""), headers.get("Subject", ""), forward_from
            )
        else:
            data = rewrite(
                raw, forward_from, forward_to, spam=receipt["spamVerdict"]["status"] == "FAIL"
            )
        ses.send_raw_email(
            Source=forward_from, Destinations=[forward_to], RawMessage={"Data": data}
        )
        recipients = ", ".join(a for _, a in getaddresses(mail["commonHeaders"].get("to", [])))
        print(f"Forwarded {mail['messageId']} for {recipients}")
