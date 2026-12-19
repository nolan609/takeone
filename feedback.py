"""Contact « Signaler un problème » de TakeOne.

Deux canaux, selon la configuration :

- Un formulaire web en ligne (``FORM_URL``) ouvert dans le navigateur de la
  personne : c'est le canal principal, il ne demande aucun logiciel mail.
- À défaut, le client mail par défaut via une URL ``mailto:``.

Si aucun canal ne peut s'ouvrir, l'adresse de support est copiée dans le
presse-papier pour que la personne puisse l'utiliser manuellement.
TakeOne n'a ni serveur ni mot de passe à gérer.
"""

from __future__ import annotations

from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

SUPPORT_EMAIL = "nolan.lebouquin+takeone@ik.me"
# URL du formulaire web en ligne (canal principal). À renseigner une fois le
# formulaire créé sur le service de formulaire choisi.
FORM_URL = ""

MAIL_SUBJECT = "TakeOne — Signalement d’un problème"
MAIL_BODY = """Bonjour,

Décris ici le problème rencontré dans TakeOne :

- Ce que j’étais en train de faire :
- Ce qui s’est passé :
- Ce que j’attendais :

Version de TakeOne : 1.0.0
"""


def contact_url() -> QUrl:
    """URL du canal de contact : formulaire web si configuré, sinon mailto."""
    if FORM_URL:
        return QUrl(FORM_URL)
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
