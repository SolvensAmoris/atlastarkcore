from pydantic import ValidationError
import pytest

from app import Epoca, Integracion, NodoAtlas, mapear_evento_usgs


def sample_feature():
    return {
        "type": "Feature",
        "id": "ci-test-event",
        "properties": {
            "mag": 4.2,
            "place": "10 km NW of Test City",
            "time": 1796200000000,
            "updated": 1796200100000,
            "url": "https://earthquake.usgs.gov/earthquakes/eventpage/ci-test-event",
        },
        "geometry": {"type": "Point", "coordinates": [-116.3, 31.8, 8.4]},
    }


def test_usgs_mapping_carries_source_license_and_provenance():
    node = mapear_evento_usgs(sample_feature(), 1796200200000)
    assert node.fuente_id == "earthquake-usgs-gov"
    assert node.tipo_ubicacion == "observacion"
    assert node.licencia == "dominio_publico_eeuu"
    assert node.procedencia["organismo"] == "U.S. Geological Survey (USGS)"
    assert node.procedencia["feed"] == "all_day.geojson"
    assert node.procedencia["endpoint"].endswith("/all_day.geojson")
    assert node.procedencia["evento_id"] == "ci-test-event"
    assert node.procedencia["feed_generated_ms"] == 1796200200000
    assert node.procedencia["atribucion"] == "Credit: U.S. Geological Survey"
    assert node.meta["depth_km"] == 8.4


def test_agua_nodes_reject_missing_provenance():
    with pytest.raises(ValidationError, match="procedencia USGS completa"):
        NodoAtlas(
            id="usgs-invalid",
            titulo="Evento sin procedencia",
            lat=31.8,
            lon=-116.3,
            elemento="AGUA",
            epoca=Epoca(anio=2026, presente=True),
            fuente_id="earthquake-usgs-gov",
            integracion=Integracion(modo="api_viva"),
            evidencia="dato_primario",
            tipo_ubicacion="observacion",
            licencia="dominio_publico_eeuu",
            procedencia={},
        )


def test_usgs_mapping_rejects_event_without_coordinates():
    feature = sample_feature()
    feature["geometry"]["coordinates"] = []
    with pytest.raises(ValueError, match="sin coordenadas"):
        mapear_evento_usgs(feature)
