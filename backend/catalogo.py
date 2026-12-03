"""Catálogo pequeño y validado de fuentes del MVP."""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalogo" / "fuentes.json"

Elemento = Literal["TIERRA", "AGUA", "FUEGO", "AIRE"]
Decision = Literal["integrar", "referencia", "posponer", "descartar", "pendiente"]
Estado = Literal["IMPLEMENTADA", "PENDIENTE", "DEGRADADA", "ENLACE_REFERENCIA", "ENLACE_NO_VERIFICADO", "EXCLUIDA"]
TipoUbicacion = Literal["observacion", "dato_calculado", "estimacion", "sede_o_ancla", "sin_geo"]
Modo = Literal["api_viva", "api_datos", "feed_batch", "archivo_estatico", "deep_link", "embed", "calculo_local"]
Licencia = Literal["verificada", "mixta", "restringida", "pendiente"]
PoliticaRegistro = Literal["atribucion", "por_registro", "cc0_condicional", "por_jurisdiccion", "cc_by_sa", "referencia"]
LicenciaDatos = Literal["dominio_publico_eeuu", "cc0", "cc_by_sa", "mixta", "restringida", "pendiente"]

class Fuente(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    dominio: str
    elemento: Elemento
    descripcion: str
    decision_catalogo: Decision = "pendiente"
    estado: Estado = "PENDIENTE"
    tipo_ubicacion: Optional[TipoUbicacion] = None
    modo: Optional[Modo] = None
    url_publica: Optional[str] = None
    endpoint: Optional[str] = None
    requiere_clave: Optional[bool] = None
    licencia_uso: Licencia = "pendiente"
    licencia_datos: Optional[LicenciaDatos] = None
    atribucion: Optional[str] = None
    licencia_url: Optional[str] = None
    politica_licencia_registro: PoliticaRegistro
    campo_licencia: str
    verificacion: Literal["confirmada", "parcial", "pendiente"] = "pendiente"
    notas: str = ""

    @model_validator(mode="after")
    def coherencia(self):
        if self.decision_catalogo == "integrar":
            if self.modo is None or self.licencia_uso == "pendiente" or self.verificacion == "pendiente":
                raise ValueError("integrar exige modo, licencia definida y verificación")
            if not self.endpoint:
                raise ValueError("integrar exige endpoint")
        if self.estado == "IMPLEMENTADA":
            if self.licencia_uso != "verificada":
                raise ValueError("IMPLEMENTADA exige licencia de fuente verificada")
            if self.tipo_ubicacion is None or self.licencia_datos is None:
                raise ValueError("IMPLEMENTADA exige tipo_ubicacion y licencia_datos explícitos")
        if self.licencia_datos == "dominio_publico_eeuu" and (not self.atribucion or not self.licencia_url):
            raise ValueError("dominio_publico_eeuu exige atribucion y licencia_url")
        if self.tipo_ubicacion == "sin_geo" and self.estado == "IMPLEMENTADA":
            raise ValueError("una fuente sin_geo no se implementa como nodo del globo")
        return self

class Catalogo(BaseModel):
    version: str
    politica: str
    fuentes: list[Fuente]

    @model_validator(mode="after")
    def integridad(self):
        ids = [f.id for f in self.fuentes]
        if len(ids) != len(set(ids)):
            raise ValueError("ids duplicados")
        return self

@lru_cache(maxsize=1)
def cargar_catalogo() -> Catalogo:
    return Catalogo.model_validate(json.loads(CATALOG_PATH.read_text(encoding="utf-8")))

def fuente_por_id(id_: str) -> Fuente | None:
    return next((f for f in cargar_catalogo().fuentes if f.id == id_), None)
