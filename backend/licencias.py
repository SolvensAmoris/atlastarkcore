"""Filtros conservadores de reutilización a nivel de registro."""
from __future__ import annotations

def registro_reutilizable(fuente_id: str, registro: dict) -> bool:
    """True solo cuando el propio registro acredita una condición aceptada."""
    if not isinstance(registro, dict):
        return False
    if fuente_id == "metmuseum-org":
        return registro.get("isPublicDomain") is True
    if fuente_id == "clevelandart-org":
        return str(registro.get("share_license_status", "")).upper() == "CC0"
    if fuente_id == "artic-edu":
        return registro.get("is_public_domain") is True
    if fuente_id == "archive-org":
        license_url = str(registro.get("licenseurl") or "").strip().lower()
        return bool(license_url) and any(token in license_url for token in (
            "creativecommons.org/publicdomain/zero/1.0",
            "creativecommons.org/licenses/by/",
            "creativecommons.org/licenses/by-sa/",
            "creativecommons.org/publicdomain/mark/1.0",
        ))
    if fuente_id == "loc-gov":
        rights = " ".join(str(x) for x in (registro.get("rights") or []))
        advisory = str(registro.get("rights_advisory") or "")
        combined = (rights + " " + advisory).lower()
        return "no known restrictions" in combined and "rights not evaluated" not in combined
    return False
