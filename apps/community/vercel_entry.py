"""Point d'entrée du portail hébergé, sans services privés."""

import os

if os.environ.get("OCN_COMMUNITY_ORIGIN") != "https://open.compute.org":
    raise RuntimeError("Origine de production manquante ou inattendue")

from community import app

__all__ = ["app"]
