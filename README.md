# AtlaStarkcore · Atlas Vivo · MVP 0.1

Atlas geográfico experimental con cuatro capas: TIERRA, AGUA, FUEGO y AIRE. El estado de cada capa se describe según las fuentes realmente conectadas.

## Estado actual

- **AGUA:** sismos recientes del feed GeoJSON diario de USGS, consultados en vivo. Es la única capa con eventos integrados en el globo.
- **TIERRA:** exploración geográfica de artículos de Wikipedia alrededor de un punto. Los resultados son consultas externas, no nodos del catálogo ni observaciones físicas verificadas.
- **FUEGO y AIRE:** sin datos geográficos integrados.
- **Nodos estáticos:** ninguno. La semilla `SEED` está vacía; no se incorporan anclas hasta disponer de procedencia geográfica independiente.

## Autoría

- **Autor:** Luis Alberto Burciaga Miker
- **Organización:** StarkCore Labs
- **Ubicación:** Ensenada, Baja California, México.

## Arquitectura

- **API:** FastAPI y Pydantic.
- **Interfaz:** HTML y Globe.gl.
- **Catálogo:** `catalogo/fuentes.json`, cargado y validado al iniciar la aplicación.
- **Entrada de Vercel:** `api/index.py`, que importa `backend.app:app`.
- **Fuentes conectadas:** USGS Earthquake GeoJSON y Wikipedia geosearch.
- **Persistencia:** SQLite en `/tmp/atlastarkcore-atlas.db`. En Vercel, `/tmp` es efímero.
- **Caché:** memoria por instancia; puede reiniciarse entre invocaciones.
- **Visualización:** Globe.gl y texturas desde CDN; el navegador necesita conexión externa.

## Procedencia y licencias de datos

Cada evento sísmico incluye `fuente_id`, `tipo_ubicacion=observacion`, `licencia=dominio_publico_eeuu` y un objeto `procedencia` con organismo, programa, feed, endpoint, identificador del evento, marcas de actualización y atribución.

USGS indica que los datos producidos por la institución son de dominio público en Estados Unidos y solicita crédito de fuente. AtlaStarkcore conserva y muestra la atribución **“Credit: U.S. Geological Survey”**. Los contenidos de terceros publicados en sitios USGS pueden tener derechos distintos y deben evaluarse por separado.

Los resultados de Wikipedia son registros de geosearch y conservan el enlace al artículo. Su reutilización debe respetar la licencia y atribución aplicables al contenido de cada página.

La licencia MIT de este repositorio cubre el software y su documentación original; no concede derechos sobre datos, marcas, imágenes, bibliotecas o servicios externos.

## Ejecutar localmente

Desde la raíz del repositorio:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app:app --reload
```

Abrir `http://127.0.0.1:8000`. La documentación interactiva de la API está en `/docs`.

## Endpoints

- `GET /api/health`
- `GET /api/config`
- `GET /api/catalogo`
- `GET /api/nodos?t=2026&elementos=TIERRA,AGUA,FUEGO,AIRE`
- `GET /api/explorar?lat=19.4&lon=-99.1&radio=10000`
- `GET /api/nodos/{id}/enlace` (nodos persistidos; no resuelve los resultados dinámicos de USGS o Wikipedia).

## Límites conocidos

- SQLite y la caché en memoria son efímeras en Vercel. No deben usarse para guardar contribuciones ni datos de usuarios.
- Los eventos USGS pueden actualizarse o revisarse después de su publicación.
- Los resultados de Wikipedia son exploración geográfica, no validación independiente de cada afirmación del artículo.
- La etiqueta de evidencia describe el tipo de registro; no valida por sí sola su contenido.
- Globe.gl y sus texturas dependen de CDN externos.

## Demo

[https://atlastarkcore.vercel.app](https://atlastarkcore.vercel.app)

## Licencia del software

MIT. Consulta el archivo [LICENSE](LICENSE).
