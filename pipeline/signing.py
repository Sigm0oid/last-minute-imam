"""Signed, expiring links for supporter PDFs.

Must match site/functions/api/pdf/[slug].ts:
  key = "pdf/<slug>.pdf" or "pdf/<slug>.short.pdf"
  sig = hex(HMAC-SHA256(secret, f"{key}|{exp}"))
"""

from __future__ import annotations

import hashlib
import hmac
import time


def r2_key(slug: str, version: str = "full") -> str:
  return f"pdf/{slug}.short.pdf" if version == "short" else f"pdf/{slug}.pdf"


def sign(key: str, exp: int, secret: str) -> str:
  return hmac.new(secret.encode(), f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()


def pdf_url(site_url: str, slug: str, version: str, days: int, secret: str,
            now: float | None = None) -> str:
  exp = int((time.time() if now is None else now) + days * 86400)
  sig = sign(r2_key(slug, version), exp, secret)
  v = "&v=short" if version == "short" else ""
  return f"{site_url.rstrip('/')}/api/pdf/{slug}?exp={exp}&sig={sig}{v}"
