# AtlaStarkcore · Atlas Vivo MVP 0.1

Atlas geográfico experimental organizado en cuatro capas: TIERRA, AGUA, FUEGO y AIRE. Incluye filtro temporal, exploración geográfica con Wikipedia y sismicidad reciente de USGS.

## Demo

La aplicación se publica mediante Vercel desde la rama `main`.

## Arquitectura

- **API:** FastAPI + Pydantic.
- **Interfaz:** HTML + Globe.gl.
- **Fuentes externas:** USGS Earthquake GeoJSON y Wikipedia geosearch.
- **Datos semilla:** SQLite reconstruida al iniciar la función.
- **Despliegue:** Vercel Python Functions.

## Ejecutar localmente

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app:app --reload
```

Abrir `http://127.0.0.1:8000` y `/docs` para la API.

## Endpoints

- `GET /api/health`
- `GET /api/config`
- `GET /api/nodos?t=2026&elementos=TIERRA,AGUA,FUEGO,AIRE`
- `GET /api/explorar?lat=19.4&lon=-99.1&radio=10000`

## Límites conocidos

La base SQLite vive en `/tmp` en Vercel y es efímera. Los seis nodos iniciales se reconstruyen automáticamente; no debe usarse para persistir contribuciones o datos de usuarios. La caché USGS/Wikipedia es por instancia y puede reiniciarse entre invocaciones. Globe.gl y sus texturas se sirven desde CDN, por lo que el navegador necesita conexión externa.

Los nodos iniciales son anclas demostrativas, no un catálogo histórico exhaustivo. La etiqueta de evidencia describe el tipo de registro del MVP y no constituye por sí sola validación independiente de cada afirmación.

## Licencia

Pendiente de definir.
