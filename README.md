# Sistema de alerta temprana de dengue en el Perú

Tablero interactivo (Streamlit) que muestra, por provincia, el pronóstico de casos de dengue a 4 y 8 semanas y un
semáforo de alerta basado en el canal endémico. Cubre 34 provincias de Piura, Tumbes, Lambayeque, La Libertad,
Loreto, San Martín y Ucayali.

- **Validación:** 2023–2025 con origen móvil; **prueba:** 2026, un año que el modelo no vio.
- **Modelo:** ensamble LightGBM + SARIMA, comparado con persistencia y estacional ingenuo.
- **Pestañas:** semáforo, provincia, «¿acertó el modelo?», clima 2026, evolución animada y presentación en video.

Este repositorio contiene solo lo necesario para ver el tablero: los resultados ya calculados (`data/`), no el
entrenamiento de los modelos.

## Ejecutar en local

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Fuentes de datos (públicas)

- CDC Perú: vigilancia epidemiológica de dengue (Plataforma Nacional de Datos Abiertos), 2015–2025; casos 2026 de la
  sala situacional de enfermedades metaxénicas del CDC.
- NASA POWER: temperatura, lluvia y humedad.
- NOAA CPC: anomalía de El Niño 1+2.
- Límites provinciales: juaneladio/peru-geojson (MPL-2.0).

Trabajo final de curso universitario. Los pronósticos son académicos y no sustituyen la vigilancia oficial.
