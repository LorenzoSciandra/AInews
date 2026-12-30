"""Impostazioni per la suite di test: stesse del sito, ma senza file statici compilati e con host di prova."""

import os

os.environ.setdefault("AINEWS_TESTING", "1")
os.environ["AINEWS_USER_AGENT"] = "AINewsBot/0.1 (prove automatiche)"

from .settings import *  # noqa: E402,F403

ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # solo per velocità nei test
AINEWS = {**AINEWS, "HTTP_TIMEOUT_S": 5}  # noqa: F405
AINEWS["RESONANCE"] = {**AINEWS["RESONANCE"], "network": False}  # nessuna chiamata esterna nei test
LOCAL_TRANSLATION = False
AINEWS["AUTO_PUBLISH_ENABLED"] = False  # indipendente dalla configurazione locale
