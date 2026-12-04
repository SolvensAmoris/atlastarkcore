"""AtlaStarkcore · Atlas Vivo · MVP v0.1."""
from __future__ import annotations
import asyncio, json, logging, os, sqlite3, time
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any, Literal, Optional
import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from backend.catalogo import cargar_catalogo, fuente_por_id

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("atlas")
BASE = Path(__file__).resolve().parent
# Vercel's function filesystem is read-only; /tmp is writable but ephemeral.
DB_PATH = Path("/tmp/atlastarkcore-atlas.db")
FRONT = BASE.parent / "frontend"
PRESENTE = date.today().year
UA = {"User-Agent": "AtlaStarkcore/0.1 (research atlas; https://github.com/SolvensAmoris/atlastarkcore)"}
# Fail closed: validate the source catalog during application import/startup.
CATALOGO = cargar_catalogo()
Elemento = Literal["TIERRA", "AGUA", "FUEGO", "AIRE"]
ModoIntegracion = Literal["api_viva", "api_datos", "feed_batch", "archivo_estatico", "deep_link", "embed", "calculo_local"]
TipoUbicacion = Literal["observacion", "dato_calculado", "estimacion", "sede_o_ancla", "sin_geo"]
LicenciaNodo = Literal["dominio_publico_eeuu", "cc0", "cc_by_sa", "mixta", "restringida", "pendiente"]

class Epoca(BaseModel):
    anio: Optional[int] = None
    anio_fin: Optional[int] = None
    presente: bool = False

class Integracion(BaseModel):
    modo: ModoIntegracion
    ttl_s: Optional[int] = None
    plantilla: Optional[str] = None

class NodoAtlas(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9\-]*$")
    titulo: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    elemento: Elemento
    epoca: Epoca = Field(default_factory=Epoca)
    fuente_id: str
    integracion: Integracion
    evidencia: Literal["dato_primario", "visualizacion", "simulacion"]
    tipo_ubicacion: Optional[TipoUbicacion] = None
    licencia: Optional[LicenciaNodo] = None
    procedencia: dict[str, Any] = Field(default_factory=dict)
    url: Optional[str] = None
    meta: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def invariantes(self):
        if self.elemento == "AGUA":
            if self.integracion.modo != "api_viva" or not self.epoca.presente:
                raise ValueError("AGUA exige api_viva y epoca.presente=true")
            if self.tipo_ubicacion != "observacion":
                raise ValueError("AGUA exige tipo_ubicacion=observacion")
            if self.licencia != "dominio_publico_eeuu":
                raise ValueError("AGUA exige licencia USGS declarada")
            required = {"organismo", "feed", "endpoint", "evento_id", "atribucion", "licencia_url"}
            if not required.issubset(self.procedencia):
                raise ValueError("AGUA exige procedencia USGS completa")
        if self.elemento == "TIERRA" and self.evidencia == "simulacion":
            raise ValueError("TIERRA no admite evidencia simulacion")
        return self

SEED = []  # No sembrar sedes institucionales como si fueran observaciones geográficas.

def db():
    con=sqlite3.connect(DB_PATH, timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS nodos (id TEXT PRIMARY KEY, json TEXT NOT NULL)")
    return con

def sembrar():
    with closing(db()) as con:
        for d in SEED:
            n=NodoAtlas.model_validate(d)
            con.execute("INSERT OR IGNORE INTO nodos VALUES (?,?)",(n.id,n.model_dump_json()))
        con.commit()

def leer_nodos():
    with closing(db()) as con:
        return [NodoAtlas.model_validate_json(r[0]) for r in con.execute("SELECT json FROM nodos")]

def visible(n,t):
    e=n.epoca
    if e.presente: return t >= PRESENTE
    if e.anio is None: return True
    fin=e.anio_fin if e.anio_fin is not None else PRESENTE
    return e.anio <= t <= fin

_cache={}
_reverse_last_request = 0.0
_reverse_lock = asyncio.Lock()

async def get_cacheado(clave,ttl,url,params=None):
    hit=_cache.get(clave)
    if hit and time.time()-hit[0]<ttl: return hit[1]
    async with httpx.AsyncClient(timeout=10,headers=UA,follow_redirects=True) as c:
        r=await c.get(url,params=params); r.raise_for_status(); data=r.json()
    _cache[clave]=(time.time(),data)
    return data

def mapear_evento_usgs(feature: dict[str, Any], feed_generated_ms: Optional[int] = None) -> NodoAtlas:
    """Map one USGS event to a globe node with explicit source and license provenance."""
    source = fuente_por_id("earthquake-usgs-gov")
    if source is None or source.estado != "IMPLEMENTADA" or source.licencia_uso != "verificada":
        raise ValueError("USGS no está habilitado por el catálogo validado")
    if source.modo != "api_viva" or not source.endpoint:
        raise ValueError("La fuente USGS no tiene endpoint api_viva válido")
    if source.tipo_ubicacion != "observacion" or source.licencia_datos != "dominio_publico_eeuu":
        raise ValueError("El catálogo USGS no declara observacion y dominio_publico_eeuu")
    if not source.atribucion or not source.licencia_url:
        raise ValueError("El catálogo USGS no declara atribución y referencia de licencia")
    props = feature.get("properties") or {}
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates") or []
    event_id = feature.get("id")
    if len(coords) < 2 or not event_id:
        raise ValueError("Evento USGS sin coordenadas o identificador")
    lon, lat = coords[:2]
    depth_km = coords[2] if len(coords) > 2 else None
    mag = props.get("mag")
    event_url = props.get("url")
    return NodoAtlas(
        id=f"usgs-{event_id}",
        titulo=f"M{mag if mag is not None else '?'} · {props.get('place','')}",
        lat=lat,
        lon=lon,
        elemento="AGUA",
        epoca=Epoca(anio=PRESENTE, presente=True),
        fuente_id=source.id,
        integracion=Integracion(modo="api_viva", ttl_s=60),
        evidencia="dato_primario",
        tipo_ubicacion=source.tipo_ubicacion,
        licencia=source.licencia_datos,
        procedencia={
            "organismo": "U.S. Geological Survey (USGS)",
            "programa": "Earthquake Hazards Program / ComCat",
            "feed": "all_day.geojson",
            "endpoint": source.endpoint,
            "feed_generated_ms": feed_generated_ms,
            "evento_id": event_id,
            "evento_url": event_url,
            "evento_actualizado_ms": props.get("updated"),
            "atribucion": source.atribucion,
            "licencia": "Datos producidos por USGS: dominio público en EE. UU.; USGS solicita crédito de fuente.",
            "licencia_url": source.licencia_url,
        },
        url=event_url,
        meta={"mag": mag, "time_ms": props.get("time"), "depth_km": depth_km},
    )

async def usgs_nodos():
    source = fuente_por_id("earthquake-usgs-gov")
    if source is None or source.estado != "IMPLEMENTADA" or not source.endpoint:
        log.error("USGS no habilitado por catálogo")
        return [], "catalogo"
    try:
        geo=await get_cacheado("usgs",60,source.endpoint)
    except Exception as exc:
        log.warning("USGS no disponible: %s",exc); return [],"error"
    generated = (geo.get("metadata") or {}).get("generated")
    out=[]
    for feature in geo.get("features",[]):
        try:
            out.append(mapear_evento_usgs(feature, generated))
        except (ValueError,KeyError,TypeError) as exc:
            log.warning("Evento USGS excluido por estructura inválida: %s",exc)
            continue
    return out,"ok"

async def efemerides_wikipedia(month: int, day: int):
    """Efemérides globales; caché por día/mes, no por visitante."""
    url = f"https://api.wikimedia.org/feed/v1/wikipedia/es/onthisday/all/{month:02d}/{day:02d}"
    try:
        data = await get_cacheado(f"wiki-onthisday:{month:02d}:{day:02d}", 86400, url)
    except Exception as exc:
        log.warning("Efemérides Wikipedia no disponibles: %s", exc)
        raise HTTPException(502, "Efemérides no disponibles") from exc
    from urllib.parse import quote
    events = []
    for item in data.get("events", [])[:8]:
        pages = item.get("pages") or []
        page = pages[0] if pages else {}
        page_url = ((page.get("content_urls") or {}).get("desktop") or {}).get("page")
        if not page_url and page.get("title"):
            page_url = "https://es.wikipedia.org/wiki/" + quote(page["title"].replace(" ", "_"))
        if not item.get("text") or not page_url:
            continue
        events.append({
            "anio": item.get("year"),
            "descripcion": item["text"],
            "titulo": page.get("normalizedtitle") or page.get("title") or "Artículo relacionado",
            "url": page_url,
            "fuente": "Wikipedia en español",
            "licencia": "CC BY-SA 4.0",
            "licencia_url": "https://creativecommons.org/licenses/by-sa/4.0/deed.es",
            "atribucion": "Wikipedia en español; contenido bajo CC BY-SA 4.0. Consulta el artículo original y su historial de autores.",
        })
    return events


async def explorar_wiki(lat,lon,radio):
    params={"action":"query","list":"geosearch","gscoord":f"{lat}|{lon}","gsradius":max(10,min(radio,10000)),"gslimit":20,"format":"json"}
    try: data=await get_cacheado(f"wiki:{lat:.2f}:{lon:.2f}:{radio}",86400,"https://es.wikipedia.org/w/api.php",params)
    except Exception as exc: log.warning("Wikipedia no disponible: %s",exc); return []
    out=[]
    for g in data.get("query",{}).get("geosearch",[]):
        try: out.append(NodoAtlas(id=f"wiki-{g['pageid']}",titulo=g["title"],lat=g["lat"],lon=g["lon"],elemento="TIERRA",fuente_id="wikipedia-org",integracion=Integracion(modo="api_datos",ttl_s=86400),evidencia="dato_primario",url=f"https://es.wikipedia.org/?curid={g['pageid']}"))
        except (KeyError,ValueError,TypeError): continue
    return out

sembrar()
app=FastAPI(title="AtlaStarkcore · Atlas Vivo",version="0.1.0")

@app.get("/api/health")
def health():
    return {"ok":True,"app":"AtlaStarkcore","version":"0.1.0","storage":"ephemeral-seed"}

@app.get("/api/clock")
def clock(request: Request, response: Response):
    """Devuelve zona horaria aproximada de la IP; nunca expone la IP del visitante."""
    headers = request.headers
    timezone = headers.get("x-vercel-ip-timezone")
    city = headers.get("x-vercel-ip-city")
    country = headers.get("x-vercel-ip-country")
    region = headers.get("x-vercel-ip-country-region")
    from urllib.parse import unquote
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return {"timezone": timezone, "city": unquote(city) if city else None,
            "country": country, "region": region, "source": "ip" if timezone else "device"}

async def consultar_wikidata_eventos(desde: int, hasta: int, limite: int):
    """Eventos Wikidata con fecha explícita y coordenadas propias del ítem."""
    endpoint = "https://query-next.wikidata.org/sparql"
    query = f"""
    SELECT ?item ?itemLabel ?date ?dateProperty ?datePrecision ?coord ?coordSource WHERE {{
      ?item wdt:P31/wdt:P279* wd:Q1656682 .
      {{
        ?item p:P585 ?dateStatement .
        ?dateStatement psv:P585 ?dateValue .
        ?dateValue wikibase:timeValue ?date ; wikibase:timePrecision ?datePrecision .
        BIND("P585" AS ?dateProperty)
      }} UNION {{
        ?item p:P580 ?dateStatement .
        ?dateStatement psv:P580 ?dateValue .
        ?dateValue wikibase:timeValue ?date ; wikibase:timePrecision ?datePrecision .
        BIND("P580" AS ?dateProperty)
      }}
      {{
        ?item wdt:P625 ?coord .
        BIND("P625_directo" AS ?coordSource)
      }} UNION {{
        ?item wdt:P276 ?place .
        ?place wdt:P625 ?coord .
        BIND("P276_lugar_asociado" AS ?coordSource)
      }}
      FILTER(YEAR(?date) >= {desde} && YEAR(?date) <= {hasta})
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }}
    }}
    ORDER BY ?date
    LIMIT {limite}
    """
    key = f"wikidata-events:{desde}:{hasta}:{limite}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 21600:
        data = hit[1]
    else:
        try:
            async with httpx.AsyncClient(timeout=25, headers={
                **UA, "Accept": "application/sparql-results+json"
            }, follow_redirects=True) as client:
                response = await client.post(
                    endpoint, data={"query": query, "timeout": "20s"},
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                response.raise_for_status()
                data = response.json()
            _cache[key] = (time.time(), data)
        except httpx.HTTPStatusError as exc:
            status = 503 if exc.response.status_code == 429 else 502
            raise HTTPException(status, "Wikidata no está disponible; intenta más tarde") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "No fue posible consultar Wikidata") from exc

    import re
    bindings = data.get("results", {}).get("bindings", [])
    results = []
    for row in bindings:
        item_uri = row.get("item", {}).get("value", "")
        coord = row.get("coord", {}).get("value", "")
        match = re.search(r"POINT\(\s*([-+0-9.]+)\s+([-+0-9.]+)\s*\)", coord, re.IGNORECASE)
        if not match or "/entity/" not in item_uri:
            continue
        try:
            lon, lat = float(match.group(1)), float(match.group(2))
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                continue
            date_value = row.get("date", {}).get("value", "")
            year_match = re.match(r"^[+-]?(\d{4,})", date_value)
            if not year_match:
                continue
            year = int(year_match.group(1))
            if not desde <= year <= hasta:
                continue
            qid = item_uri.rsplit("/", 1)[-1]
            label = row.get("itemLabel", {}).get("value") or qid
            precision = int(row.get("datePrecision", {}).get("value", 0))
            results.append({
                "id": qid, "titulo": label, "anio": year, "fecha": date_value,
                "precision_fecha": precision,
                "precision_fecha_label": {9: "año", 10: "mes", 11: "día"}.get(precision, "fecha"),
                "lat": lat, "lon": lon, "url": item_uri, "fuente": "Wikidata",
                "tipo_ubicacion": row.get("coordSource", {}).get("value", "desconocido"),
                "evidencia": "fecha " + row.get("dateProperty", {}).get("value", "desconocida") + " y coordenada " + row.get("coordSource", {}).get("value", "desconocida"),
                "nota": "Si la coordenada procede de P276, representa un lugar asociado al evento, no necesariamente su punto exacto."
            })
        except (TypeError, ValueError):
            continue
    return {"eventos": results, "filas_recibidas": len(bindings),
            "filas_descartadas": len(bindings) - len(results)}


@app.get("/api/historia")
async def historia(desde: int = Query(1900, ge=1, le=PRESENTE),
                   hasta: int = Query(PRESENTE, ge=1, le=PRESENTE),
                   limite: int = Query(30, ge=1, le=50)):
    """Prototipo global: solo eventos con fecha P585 y coordenadas P625."""
    if hasta < desde:
        raise HTTPException(400, "El año final debe ser igual o posterior al inicial")
    if hasta - desde > 100:
        raise HTTPException(400, "El intervalo máximo de consulta es de 100 años")
    consulta = await consultar_wikidata_eventos(desde, hasta, limite)
    eventos = consulta["eventos"]
    return {"desde": desde, "hasta": hasta, "alcance": "global",
            "fuente_id": "wikidata-events",
            "criterios": ["P31 = evento o subtipo de evento (Q1656682)", "P585 = punto en el tiempo o P580 = inicio", "P625 = coordenadas directas o del lugar asociado mediante P276"],
            "filas_recibidas": consulta["filas_recibidas"],
            "filas_descartadas": consulta["filas_descartadas"],
            "total": len(eventos), "eventos": eventos}


@app.get("/api/efemerides")
async def efemerides(response: Response, fecha: str = Query(...)):
    """Efemérides globales del día/mes local enviado por el navegador."""
    if len(fecha) != 5 or fecha[2] != "/" or not fecha[:2].isdigit() or not fecha[3:].isdigit():
        raise HTTPException(400, "Fecha inválida; usa MM/DD")
    try:
        month, day = (int(part) for part in fecha.split("/"))
        date(2000, month, day)
    except (ValueError, TypeError):
        raise HTTPException(400, "Fecha inválida; usa MM/DD")
    response.headers["Cache-Control"] = "public, s-maxage=86400, stale-while-revalidate=3600"
    return {
        "fecha": f"{month:02d}/{day:02d}",
        "alcance": "global",
        "eventos": await efemerides_wikipedia(month, day),
        "fuente_id": "wikipedia-onthisday",
        "licencia": "CC BY-SA 4.0",
        "licencia_url": "https://creativecommons.org/licenses/by-sa/4.0/deed.es",
        "atribucion": "Wikipedia en español; contenido bajo CC BY-SA 4.0.",
    }



@app.get("/api/lugar")
async def lugar(lat: float = Query(..., ge=-90, le=90),
                lon: float = Query(..., ge=-180, le=180)):
    """Nombre del lugar bajo el centro del mapa mediante Nominatim; no usa GPS del visitante."""
    global _reverse_last_request
    lat_key, lon_key = round(lat, 2), round(lon, 2)
    key = f"reverse-place:{lat_key:.2f}:{lon_key:.2f}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 2592000:
        data = hit[1]
    else:
        # Nominatim exige identificar la aplicación, cachear y respetar como máximo 1 req/s.
        async with _reverse_lock:
            hit = _cache.get(key)
            if hit and time.time() - hit[0] < 2592000:
                data = hit[1]
            else:
                wait = max(0.0, 1.1 - (time.monotonic() - _reverse_last_request))
                if wait:
                    await asyncio.sleep(wait)
                try:
                    async with httpx.AsyncClient(timeout=12, headers={
                        **UA, "Accept-Language": "es"
                    }, follow_redirects=True) as client:
                        response = await client.get(
                            "https://nominatim.openstreetmap.org/reverse",
                            params={"format": "jsonv2", "lat": lat_key, "lon": lon_key,
                                    "zoom": 10, "addressdetails": 1}
                        )
                        response.raise_for_status()
                        data = response.json()
                    _reverse_last_request = time.monotonic()
                    _cache[key] = (time.time(), data)
                except (httpx.HTTPError, ValueError) as exc:
                    log.warning("Nominatim no disponible: %s", exc)
                    raise HTTPException(502, "Nombre del lugar no disponible") from exc
    address = data.get("address") or {}
    locality = (address.get("city") or address.get("town") or address.get("village")
                or address.get("municipality") or address.get("suburb")
                or address.get("county"))
    return {
        "localidad": locality,
        "estado": address.get("state") or address.get("region"),
        "pais": address.get("country"),
        "fuente": "OpenStreetMap Nominatim",
    }


@app.get("/api/cesium-token")
def cesium_token(response: Response):
    """Entrega el token de visualización Cesium al cliente; Vercel lo almacena cifrado."""
    token = os.getenv("CESIUM_ION_TOKEN")
    if not token:
        raise HTTPException(503, "Cesium ion no está configurado")
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return {"accessToken": token}

@app.get("/api/config")
def config():
    return {"presente":PRESENTE,"t_min":-1600,"elementos":["TIERRA","AGUA","FUEGO","AIRE"]}

@app.get("/api/catalogo")
def catalogo():
    """Fuentes y políticas de licencia; no implica que todas estén conectadas."""
    return CATALOGO.model_dump()

@app.get("/api/nodos")
async def nodos(t:int=Query(PRESENTE,ge=-1600,le=PRESENTE),elementos:str=Query("TIERRA,AGUA,FUEGO,AIRE")):
    sel={e.strip().upper() for e in elementos.split(",") if e.strip()}
    invalid=sel-{"TIERRA","AGUA","FUEGO","AIRE"}
    if invalid: raise HTTPException(400,detail=f"Elementos no reconocidos: {', '.join(sorted(invalid))}")
    out=[n for n in leer_nodos() if n.elemento in sel and visible(n,t)]
    estado={}
    if "AGUA" in sel and t>=PRESENTE:
        vivos,estado["usgs"]=await usgs_nodos(); out+=vivos
    return {"t":t,"presente":PRESENTE,"estado":estado,"nodos":[n.model_dump() for n in out]}

@app.get("/api/explorar")
async def explorar(lat:float=Query(...,ge=-90,le=90),lon:float=Query(...,ge=-180,le=180),radio:int=Query(10000,ge=10,le=10000)):
    return {"nodos":[n.model_dump() for n in await explorar_wiki(lat,lon,radio)]}

@app.get("/api/nodos/{nodo_id}/enlace")
def enlace(nodo_id:str,zoom:int=Query(4,ge=1,le=20)):
    nodo=next((n for n in leer_nodos() if n.id==nodo_id),None)
    if nodo is None: raise HTTPException(404,"nodo no encontrado")
    url=nodo.integracion.plantilla.format(lat=nodo.lat,lon=nodo.lon,zoom=zoom) if nodo.integracion.modo=="deep_link" and nodo.integracion.plantilla else nodo.url
    return {"id":nodo.id,"url":url}

app.mount("/",StaticFiles(directory=FRONT,html=True),name="front")
