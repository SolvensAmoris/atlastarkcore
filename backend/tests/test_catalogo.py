import pytest
import app as atlas
from fastapi.testclient import TestClient
from pydantic import ValidationError
from catalogo import Catalogo, Fuente, cargar_catalogo
from licencias import registro_reutilizable

def test_catalogo_mvp_tiene_ids_unicos():
    c = cargar_catalogo()
    ids = [f.id for f in c.fuentes]
    assert len(ids) == len(set(ids))
    assert len(ids) == 11

def test_fuentes_georreferenciadas_implementadas_estan_declaradas():
    c = cargar_catalogo()
    implementadas = {f.id for f in c.fuentes
                     if f.estado == "IMPLEMENTADA" and f.tipo_ubicacion != "sin_geo"}
    assert implementadas == {"earthquake-usgs-gov", "wikidata-events"}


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


def test_efemerides_endpoint_uses_local_date_and_day_cache(monkeypatch):
    async def fake_events(month, day):
        return [{"anio": 1969, "descripcion": "Evento de prueba",
                 "titulo": "Prueba", "url": "https://es.wikipedia.org/wiki/Prueba"}]

    monkeypatch.setattr(atlas, "efemerides_wikipedia", fake_events)
    response = TestClient(atlas.app).get("/api/efemerides?fecha=12/03")
    assert response.status_code == 200
    assert response.json()["fecha"] == "12/03"
    assert response.json()["alcance"] == "global"
    assert response.headers["cache-control"].startswith("public, s-maxage=86400")


def test_efemerides_endpoint_rejects_invalid_local_date():
    response = TestClient(atlas.app).get("/api/efemerides?fecha=13/40")
    assert response.status_code == 400


def test_historia_rejects_interval_over_100_years():
    response = TestClient(atlas.app).get("/api/historia?desde=1800&hasta=2001")
    assert response.status_code == 400


def test_historia_rejects_reversed_interval():
    response = TestClient(atlas.app).get("/api/historia?desde=1950&hasta=1900")
    assert response.status_code == 400


def test_wikidata_events_catalogued_as_cc0_georeferenced_prototype():
    f = next(f for f in cargar_catalogo().fuentes if f.id == "wikidata-events")
    assert f.estado == "IMPLEMENTADA"
    assert f.tipo_ubicacion == "sede_o_ancla"
    assert f.licencia_datos == "cc0"
    assert f.endpoint == "https://query-next.wikidata.org/sparql"
