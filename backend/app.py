"""AtlaStarkcore · Atlas Vivo · MVP v0.1."""
from __future__ import annotations
import logging, sqlite3, time
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any, Literal, Optional
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("atlas")
BASE = Path(__file__).resolve().parent
# Vercel's function filesystem is read-only; /tmp is writable but ephemeral.
DB_PATH = Path("/tmp/atlastarkcore-atlas.db")
FRONT = BASE.parent / "frontend"
PRESENTE = date.today().year
UA = {"User-Agent": "AtlaStarkcore/0.1 (research atlas; https://github.com/SolvensAmoris/atlastarkcore)"}
USGS_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
Elemento = Literal["TIERRA", "AGUA", "FUEGO", "AIRE"]
ModoIntegracion = Literal["api_viva", "api_datos", "feed_batch", "archivo_estatico", "deep_link", "embed", "calculo_local"]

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
    url: Optional[str] = None
    meta: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def invariantes(self):
        if self.elemento == "AGUA" and (self.integracion.modo != "api_viva" or not self.epoca.presente):
            raise ValueError("AGUA exige api_viva y epoca.presente=true")
        if self.elemento == "TIERRA" and self.evidencia == "simulacion":
            raise ValueError("TIERRA no admite evidencia simulacion")
        return self

SEED = [
 {"id":"tierra-loc-jefferson","titulo":"Biblioteca del Congreso · Edificio Jefferson","lat":38.8887,"lon":-77.0047,"elemento":"TIERRA","epoca":{"anio":1897},"fuente_id":"loc.gov","integracion":{"modo":"api_datos","ttl_s":86400},"evidencia":"dato_primario","url":"https://www.loc.gov/"},
 {"id":"tierra-met-sede","titulo":"Museo Metropolitano de Arte · sede","lat":40.7794,"lon":-73.9632,"elemento":"TIERRA","epoca":{"anio":1880},"fuente_id":"metmuseum.org","integracion":{"modo":"api_datos","ttl_s":86400},"evidencia":"dato_primario","url":"https://www.metmuseum.org/"},
 {"id":"tierra-mapa-amsterdam-1650","titulo":"Mapa histórico georreferenciado (capa 1650–1700)","lat":52.3676,"lon":4.9041,"elemento":"TIERRA","epoca":{"anio":1650,"anio_fin":1700},"fuente_id":"oldmapsonline.org","integracion":{"modo":"deep_link","plantilla":"https://www.oldmapsonline.org/?lat={lat}&lon={lon}&zoom={zoom}"},"evidencia":"dato_primario","url":"https://www.oldmapsonline.org/"},
 {"id":"fuego-tamano-real-groenlandia","titulo":"Escala real: Groenlandia frente a África","lat":72.0,"lon":-40.0,"elemento":"FUEGO","epoca":{},"fuente_id":"thetruesize.com","integracion":{"modo":"embed"},"evidencia":"visualizacion","url":"https://thetruesize.com/"},
 {"id":"fuego-bm-poblacion","titulo":"Banco Mundial · Población total (ancla: Washington D. C.)","lat":38.9,"lon":-77.04,"elemento":"FUEGO","epoca":{},"fuente_id":"data.worldbank.org","integracion":{"modo":"api_datos","ttl_s":86400},"evidencia":"dato_primario","url":"https://data.worldbank.org/indicator/SP.POP.TOTL","meta":{"indicador":"SP.POP.TOTL"}},
 {"id":"aire-stonehenge","titulo":"Stonehenge (lugar insólito)","lat":51.1789,"lon":-1.8262,"elemento":"AIRE","epoca":{},"fuente_id":"atlasobscura.com","integracion":{"modo":"deep_link"},"evidencia":"visualizacion","url":"https://www.atlasobscura.com/"},
]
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
async def get_cacheado(clave,ttl,url,params=None):
    hit=_cache.get(clave)
    if hit and time.time()-hit[0]<ttl: return hit[1]
    async with httpx.AsyncClient(timeout=10,headers=UA,follow_redirects=True) as c:
        r=await c.get(url,params=params); r.raise_for_status(); data=r.json()
    _cache[clave]=(time.time(),data)
    return data

async def usgs_nodos():
    try: geo=await get_cacheado("usgs",60,USGS_URL)
    except Exception as exc:
        log.warning("USGS no disponible: %s",exc); return [],"error"
    out=[]
    for f in geo.get("features",[]):
        p=f.get("properties",{}); lon,lat=f["geometry"]["coordinates"][:2]; mag=p.get("mag")
        try:
            out.append(NodoAtlas(id=f"usgs-{f['id']}",titulo=f"M{mag if mag is not None else '?'} · {p.get('place','')}",lat=lat,lon=lon,elemento="AGUA",epoca=Epoca(anio=PRESENTE,presente=True),fuente_id="earthquake.usgs.gov",integracion=Integracion(modo="api_viva",ttl_s=60),evidencia="dato_primario",url=p.get("url"),meta={"mag":mag,"time_ms":p.get("time")}))
        except (ValueError,KeyError,TypeError): continue
    return out,"ok"

async def explorar_wiki(lat,lon,radio):
    params={"action":"query","list":"geosearch","gscoord":f"{lat}|{lon}","gsradius":max(10,min(radio,10000)),"gslimit":20,"format":"json"}
    try: data=await get_cacheado(f"wiki:{lat:.2f}:{lon:.2f}:{radio}",86400,"https://es.wikipedia.org/w/api.php",params)
    except Exception as exc: log.warning("Wikipedia no disponible: %s",exc); return []
    out=[]
    for g in data.get("query",{}).get("geosearch",[]):
        try: out.append(NodoAtlas(id=f"wiki-{g['pageid']}",titulo=g["title"],lat=g["lat"],lon=g["lon"],elemento="TIERRA",fuente_id="wikipedia.org",integracion=Integracion(modo="api_datos",ttl_s=86400),evidencia="dato_primario",url=f"https://es.wikipedia.org/?curid={g['pageid']}"))
        except (KeyError,ValueError,TypeError): continue
    return out

sembrar()
app=FastAPI(title="AtlaStarkcore · Atlas Vivo",version="0.1.0")

@app.get("/api/health")
def health():
    return {"ok":True,"app":"AtlaStarkcore","version":"0.1.0","storage":"ephemeral-seed"}

@app.get("/api/config")
def config():
    return {"presente":PRESENTE,"t_min":-1600,"elementos":["TIERRA","AGUA","FUEGO","AIRE"]}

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
