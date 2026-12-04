# AtlaStarkcore · Atlas Vivo · MVP 0.1

Atlas geográfico experimental con cuatro capas: TIERRA, AGUA, FUEGO y AIRE. El estado de cada capa se describe según las fuentes realmente conectadas.

## Estado actual

- **AGUA:** sismos recientes del feed GeoJSON diario de USGS, consultados en vivo. Es la única capa con eventos integrados en el globo.
- **TIERRA:** no tiene nodos precargados. Al tocar el mapa se consulta Wikipedia geosearch alrededor del punto; también puede consultarse Wikidata desde Memoria del mundo. Los resultados son referencias geográficas dinámicas, no observaciones físicas verificadas.
- **FUEGO y AIRE:** sin datos geográficos integrados.
- **Nodos estáticos:** ninguno. La semilla `SEED` está vacía; no se incorporan anclas hasta disponer de procedencia geográfica independiente.

## Autoría

- **Autor:** Luis Alberto Burciaga Miker
- **Organización:** StarkCore Labs
- **Ubicación:** Ensenada, Baja California, México.

## Arquitectura

- **API:** FastAPI y Pydantic.
- **Globo y terreno:** CesiumJS 1.138, Cesium World Terrain e imágenes aéreas de Cesium ion.
- **Interfaz:** HTML/CSS/JavaScript sin framework de frontend.
- **Catálogo:** `catalogo/fuentes.json`, cargado y validado al iniciar la aplicación.
- **Entrada de Vercel:** `api/index.py`, que importa `backend.app:app`.
- **Fuentes de datos:** USGS Earthquake GeoJSON, Wikipedia geosearch, Natural Earth (fronteras administrativas y localidades pobladas) y NASA GIBS (luces nocturnas VIIRS Black Marble).
- **Iluminación:** Cesium calcula la posición solar usando el reloj del sistema en UTC. La zona horaria local se usa únicamente para mostrar la hora al visitante.
- **Marcadores:** los nodos se actualizan sin borrar la capa anterior ni muestrear elevación de cientos de coordenadas. Los puntos se anclan relativamente al terreno; los puntos de pantalla siguen visibles a escala global y las esferas 3D aparecen al acercar. Esto evita una espera de `sampleTerrainMostDetailed` por cada refresco.
- **Nitidez y rendimiento:** resolución de render escalada moderadamente (1.15 en móvil y 1.25 en pantallas mayores) y `maximumScreenSpaceError=1.6`. Black Marble se oculta por debajo de 2.500 km de altura porque su compuesto VIIRS 2016 es global y de resolución limitada.
- **Buscador de zona:** búsqueda puntual por nombre mediante `/api/zonas`, con Nominatim de OpenStreetMap, caché temporal, control de frecuencia y atribución visible. No implementa autocompletado.
- **Contexto geográfico progresivo:** fronteras nacionales Natural Earth Admin 0 visibles desde el inicio; fronteras estatales/provinciales Admin 1 se descargan al acercar el mapa por debajo de 6.500 km; las localidades pobladas se descargan por debajo de 4.500 km. La etiqueta central cambia por escala: país, estado/provincia y localidad cercana. Las localidades se buscan dentro de 100 km y pueden mostrarse como referencia aproximada. No equivale a una delimitación municipal oficial. Natural Earth 1:50m es cartografía generalizada, no un límite jurídico ni una base catastral.
- **Persistencia:** SQLite en `/tmp/atlastarkcore-atlas.db`. En Vercel, `/tmp` es efímero.
- **Caché:** memoria por instancia; puede reiniciarse entre invocaciones.
- **Visualización:** CesiumJS y servicios externos; el navegador necesita conexión a internet.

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

Antes de iniciar, configura `CESIUM_ION_TOKEN` en el entorno local (`export CESIUM_ION_TOKEN='tu_token'`). Abrir `http://127.0.0.1:8000`. La documentación interactiva de la API está en `/docs`.

## Endpoints

- `GET /api/health`
- `GET /api/clock` (zona horaria y región aproximadas del visitante, cuando Vercel las proporciona)
- `GET /api/cesium-token` (entrega al cliente el token de visualización Cesium ion)
- `GET /api/config`
- `GET /api/catalogo`
- `GET /api/nodos?t=2026&elementos=TIERRA,AGUA,FUEGO,AIRE`
- `GET /api/explorar?lat=19.4&lon=-99.1&radio=10000`
- `GET /api/zonas?q=Hermosillo` (búsqueda puntual de topónimos vía Nominatim; caché temporal y limitación de frecuencia)
- `GET /api/nodos/{id}/enlace` (nodos persistidos; no resuelve los resultados dinámicos de USGS o Wikipedia).

## Límites conocidos

- SQLite y la caché en memoria son efímeras en Vercel. No deben usarse para guardar contribuciones ni datos de usuarios.
- Los eventos USGS pueden actualizarse o revisarse después de su publicación.
- Los resultados de Wikipedia son exploración geográfica, no validación independiente de cada afirmación del artículo.
- La etiqueta de evidencia describe el tipo de registro; no valida por sí sola su contenido.
- CesiumJS, Cesium ion, NASA GIBS, Natural Earth y Nominatim son recursos externos; su disponibilidad y cobertura no dependen de este proyecto.
- La carga progresiva reduce el trabajo inicial: las fronteras estatales y las localidades no se descargan hasta acercar el mapa. Los archivos Natural Earth se cargan completos cuando se alcanza ese nivel; todavía no hay teselas vectoriales ni filtrado por viewport.
- La capa inicial contiene los sismos USGS disponibles (variable según el feed). No contiene puntos TIERRA precargados: la semilla está vacía deliberadamente para no presentar sedes institucionales como observaciones. La ausencia de puntos TIERRA no es un fallo del renderizador.
- Nominatim público tiene capacidad limitada: máximo de una solicitud por segundo por aplicación, exige identificación mediante Referer/User-Agent, atribución y prohíbe el autocompletado. El control de frecuencia y caché implementado es por instancia; si aumenta el tráfico o se despliega con varias instancias simultáneas, debe añadirse un limitador/caché compartido o cambiar a un proveedor propio. Política: https://operations.osmfoundation.org/policies/nominatim/.
- Las luces nocturnas VIIRS Black Marble usadas por NASA GIBS son un compuesto histórico (2012/2016), no una medición en tiempo real. El terminador día/noche sí cambia con el reloj actual.
- El token de Cesium ion se almacena como variable sensible `CESIUM_ION_TOKEN` en Vercel, pero CesiumJS necesita usarlo desde el navegador. Por tanto, no es un secreto una vez entregado al cliente: debe ser de privilegios mínimos y restringirse por dominio en Cesium ion. No lo publiques en el repositorio ni en documentación.

## Demo

[https://atlastarkcore.vercel.app](https://atlastarkcore.vercel.app)

## Licencia del software

MIT. Consulta el archivo [LICENSE](LICENSE).
