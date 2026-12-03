import pytest
from pydantic import ValidationError
from catalogo import Catalogo, Fuente, cargar_catalogo
from licencias import registro_reutilizable

def test_catalogo_mvp_tiene_ids_unicos():
    c = cargar_catalogo()
    ids = [f.id for f in c.fuentes]
    assert len(ids) == len(set(ids))
    assert len(ids) == 10

def test_unica_fuente_geografica_implementada_es_usgs():
    c = cargar_catalogo()
    implementadas = [f.id for f in c.fuentes
                     if f.estado == "IMPLEMENTADA" and f.tipo_ubicacion != "sin_geo"]
    assert implementadas == ["earthquake-usgs-gov"]


def test_efemerides_wikipedia_es_feed_implementado_no_geografico():
    f = next(f for f in cargar_catalogo().fuentes if f.id == "wikipedia-onthisday")
    assert f.estado == "IMPLEMENTADA"
    assert f.tipo_ubicacion == "sin_geo"
    assert f.licencia_datos == "cc_by_sa"
    assert f.licencia_url.endswith("/by-sa/4.0/deed.es")

def test_met_solo_admite_registro_public_domain():
    assert registro_reutilizable("metmuseum-org", {"isPublicDomain": True})
    assert not registro_reutilizable("metmuseum-org", {"isPublicDomain": False})
    assert not registro_reutilizable("metmuseum-org", {})

def test_cleveland_solo_imagenes_cc0():
    assert registro_reutilizable("clevelandart-org", {"share_license_status": "CC0"})
    assert not registro_reutilizable("clevelandart-org", {"share_license_status": "Copyrighted"})

def test_aic_solo_public_domain():
    assert registro_reutilizable("artic-edu", {"is_public_domain": True})
    assert not registro_reutilizable("artic-edu", {"is_public_domain": False})

def test_archive_sin_licencia_se_excluye():
    assert not registro_reutilizable("archive-org", {})
    assert not registro_reutilizable("archive-org", {"licenseurl": ""})
    assert registro_reutilizable("archive-org", {"licenseurl": "https://creativecommons.org/publicdomain/zero/1.0/"})

def test_loc_sin_evaluar_se_excluye():
    assert registro_reutilizable("loc-gov", {"rights_advisory": "No known restrictions"})
    assert not registro_reutilizable("loc-gov", {"rights_advisory": "Rights not evaluated"})

def test_integrar_sin_endpoint_falla():
    d = {"id":"bad-source","dominio":"bad.test","elemento":"TIERRA","descripcion":"x",
         "decision_catalogo":"integrar","modo":"api_datos","licencia_uso":"verificada",
         "politica_licencia_registro":"por_registro","campo_licencia":"rights","verificacion":"confirmada"}
    with pytest.raises(ValidationError, match="endpoint"):
        Fuente.model_validate(d)

def test_ids_duplicados_fallan():
    c = cargar_catalogo().model_dump()
    c["fuentes"].append(c["fuentes"][0])
    with pytest.raises(ValidationError, match="ids duplicados"):
        Catalogo.model_validate(c)
