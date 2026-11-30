
#!/usr/bin/env python3

import argparse
import json
import logging
import os
import re
import smtplib
import ssl
import time

from pathlib import Path
from email.message import EmailMessage
from email.utils import formataddr
from dotenv import load_dotenv

load_dotenv()

STATE_FILE = Path("sent.json")
LOG_FILE = Path("applications.log")


TEMPLATES = {
    "it": {
        "subject": "Candidatura spontanea – {role}",
        "body": """
Buongiorno,

desidero sottoporre alla vostra attenzione
la mia candidatura spontanea per eventuali
opportunità di {role}.

Ho maturato circa 30 anni di esperienza
nel settore IT, occupandomi di:

- Software Engineering Full-Stack
- Linux e System Administration
- Cloud Architecture (AWS, Azure, GCP, OCI)
- Kubernetes, Docker e DevOps
- Infrastructure as Code e CI/CD
- Distributed Systems
- AI Infrastructure e LLMOps

Sono inoltre interessato a ruoli che prevedano
responsabilità di coordinamento tecnico,
definizione delle architetture e guida di team.

Sono disponibile a valutare opportunità
in Italia e in Europa, anche da remoto,
in modalità ibrida o con relocation.

In allegato trovate il mio CV.

Rimango a disposizione per un eventuale
colloquio conoscitivo.

Cordiali saluti,

{name}
"""
    },
    "en": {
        "subject": "Spontaneous application – {role}",
        "body": """
Dear Recruitment Team,

I would like to submit my spontaneous application
for potential opportunities as {role}.

I have approximately 30 years of experience
in the IT industry, working across:

- Full-Stack Software Engineering
- Linux and System Administration
- Cloud Architecture (AWS, Azure, GCP, OCI)
- Kubernetes, Docker and DevOps
- Infrastructure as Code and CI/CD
- Distributed Systems
- AI Infrastructure and LLMOps

I am also interested in positions involving
technical leadership, architecture definition,
team coordination and engineering management.

I am open to opportunities across Italy and Europe,
including remote, hybrid and relocation arrangements.

Please find my CV attached.

I would welcome the opportunity to discuss
how my experience could contribute to your team.

Kind regards,

{name}
"""
    }
}


def setup_logging():
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )


def load_emails(filename):
    emails = []

    for line in Path(filename).read_text(
        encoding="utf-8"
    ).splitlines():

        email = line.strip()

        if not email or email.startswith("#"):
            continue

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        ):
            logging.warning("Invalid email: %s", email)
            continue

        if email.lower() not in [e.lower() for e in emails]:
            emails.append(email)

    return emails


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, indent=2, ensure_ascii=False)
    )


def connect_smtp():
    server = smtplib.SMTP(
        os.environ["SMTP_HOST"],
        int(os.environ.get("SMTP_PORT", "587")),
        timeout=30
    )

    server.ehlo()
    server.starttls(context=ssl.create_default_context())
    server.ehlo()

    server.login(
        os.environ["SMTP_USER"],
        os.environ["SMTP_PASSWORD"]
    )

    return server


def create_message(email, role, lang, cv):
    template = TEMPLATES[lang]

    msg = EmailMessage()

    msg["From"] = formataddr((
        os.environ["SMTP_NAME"],
        os.environ["SMTP_EMAIL"]
    ))

    msg["To"] = email
    msg["Subject"] = template["subject"].format(role=role)

    msg.set_content(
        template["body"].format(
            role=role,
            name=os.environ["SMTP_NAME"]
        )
    )

    cv_path = Path(cv)

    if not cv_path.is_file():
        raise FileNotFoundError(cv)

    msg.add_attachment(
        cv_path.read_bytes(),
        maintype="application",
        subtype="pdf",
        filename=cv_path.name
    )

    return msg


def main():
    parser = argparse.ArgumentParser(
        description="Spontaneous job application sender"
    )

    parser.add_argument(
        "--emails",
        default="emails.txt"
    )

    parser.add_argument(
        "--cv",
        required=True
    )

    parser.add_argument(
        "--role",
        required=True
    )

    parser.add_argument(
        "--lang",
        choices=["it", "en"],
        default="en"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true"
    )

    parser.add_argument(
        "--delay",
        type=int,
        default=15
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=0
    )

    args = parser.parse_args()

    setup_logging()

    required_env = [
        "SMTP_HOST",
        "SMTP_USER",
        "SMTP_PASSWORD",
        "SMTP_EMAIL",
        "SMTP_NAME"
    ]

    missing = [
        key for key in required_env
        if not os.getenv(key)
    ]

    if missing:
        parser.error(
            f"Missing environment variables: {', '.join(missing)}"
        )

    cv_path = Path(args.cv)

    if not cv_path.is_file():
        parser.error(f"CV not found: {args.cv}")

    emails = load_emails(args.emails)

    if args.limit:
        emails = emails[:args.limit]

    state = load_state()
    server = None

    print(f"Recipients: {len(emails)}")
    print(f"Role: {args.role}")
    print(f"Language: {args.lang}")

    try:
        if not args.dry_run:
            server = connect_smtp()

        for email in emails:

            key = f"{args.role.lower()}:{args.lang}:{email.lower()}"

            if state.get(key, {}).get("status") == "sent":
                print(f"[SKIP] {email}: already sent")
                continue

            msg = create_message(
                email,
                args.role,
                args.lang,
                args.cv
            )

            if args.dry_run:
                print(
                    f"[DRY-RUN] {email} - {msg['Subject']}"
                )
                continue

            try:
                server.send_message(msg)

                state[key] = {
                    "email": email,
                    "role": args.role,
                    "language": args.lang,
                    "status": "sent"
                }

                save_state(state)

                logging.info("SENT %s", email)
                print(f"[OK] {email}")

            except Exception:
                logging.exception("FAILED %s", email)
                print(f"[ERROR] {email}")

                if server:
                    try:
                        server.quit()
                    except Exception:
                        pass

                server = connect_smtp()

            time.sleep(args.delay)

    finally:
        if server:
            try:
                server.quit()
            except Exception:
                pass


if __name__ == "__main__":
    main()
