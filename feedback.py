"""Contact « Signaler un problème » de TakeOne.

Canal principal : une **issue GitHub** ouverte dans le navigateur de la
personne sur le dépôt `nolan609/takeone`. La personne a besoin d'un compte
GitHub pour soumettre ; les issues sont publiques, comme sur la plupart des
projets open source. TakeOne n'a ni serveur ni mot de passe à gérer.

Secours : si l'URL GitHub n'est pas configurable ou ne peut pas s'ouvrir, le
client mail par défaut est utilisé via une URL ``mailto:``. Si aucun canal ne
peut s'ouvrir, l'adresse de support est copiée dans le presse-papier.
"""

from __future__ import annotations

from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

SUPPORT_EMAIL = "nolan.lebouquin+takeone@ik.me"

# Page « Nouvelle issue » du dépôt GitHub TakeOne (canal principal).
GITHUB_NEW_ISSUE_URL = "https://github.com/nolan609/takeone/issues/new"

ISSUE_TITLE = "Bug dans TakeOne"
ISSUE_BODY = """Décris le problème rencontré :

- Ce que j’étais en train de faire :
- Ce qui s’est passé :
- Ce que j’attendais :

Version de TakeOne : 1.0.0
"""

MAIL_SUBJECT = "TakeOne — Signalement d’un problème"
MAIL_BODY = ISSUE_BODY


def contact_url() -> QUrl:
    """URL du canal de contact : issue GitHub si configurée, sinon mailto."""
    if GITHUB_NEW_ISSUE_URL:
        query = f"title={quote(ISSUE_TITLE)}&body={quote(ISSUE_BODY)}"
        separator = "&" if "?" in GITHUB_NEW_ISSUE_URL else "?"
        return QUrl(f"{GITHUB_NEW_ISSUE_URL}{separator}{query}")
    query = f"subject={quote(MAIL_SUBJECT)}&body={quote(MAIL_BODY)}"
    return QUrl(f"mailto:{SUPPORT_EMAIL}?{query}")


def copy_support_email() -> bool:
    """Copie l'adresse de support dans le presse-papier (fallback)."""
    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        return False
    clipboard.setText(SUPPORT_EMAIL)
    return True


def open_report_problem() -> str:
    """Ouvre le canal de contact.

    Retourne « opened » si le canal s'est ouvert, « copied » si l'adresse de
    support a été copiée dans le presse-papier, « failed » sinon.
    """
    if QDesktopServices.openUrl(contact_url()):
        return "opened"
    if copy_support_email():
        return "copied"
    return "failed"
