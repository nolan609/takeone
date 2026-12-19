"""Signalement de problèmes via le client mail de l’utilisateur.

Au clic sur « Signaler un problème », TakeOne ouvre le logiciel mail par
défaut de la personne avec un email déjà adressé à l’adresse de support.
La personne écrit son message et l’envoie depuis son propre client mail :
TakeOne n’a ni serveur ni mot de passe à gérer.
"""

from __future__ import annotations

from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

SUPPORT_EMAIL = "nolan.lebouquin+takeone@ik.me"
SUBJECT = "TakeOne — Signalement d’un problème"
BODY = """Bonjour,

Décris ici le problème rencontré dans TakeOne :

- Ce que j’étais en train de faire :
- Ce qui s’est passé :
- Ce que j’attendais :

Version de TakeOne : 1.0.0
"""


def report_problem_url() -> QUrl:
    """URL `mailto:` pré-remplie vers l’adresse de support TakeOne."""
    query = f"subject={quote(SUBJECT)}&body={quote(BODY)}"
    return QUrl(f"mailto:{SUPPORT_EMAIL}?{query}")


def open_report_problem() -> bool:
    """Ouvre le client mail par défaut avec le message de signalement."""
    return QDesktopServices.openUrl(report_problem_url())
