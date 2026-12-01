# Pruebas de auditoría

Scripts que usó Claude para auditar cada tarea. Se escribieron para correr en un entorno aparte (`/tmp/hilda_test_env`, una copia de `app/` y `templates/`), así que para usarlos en otro lado hay que ajustar esa ruta al principio de cada uno.

- Nunca llaman a la API real de Mercado Pago: interceptan las llamadas HTTP y usan un token falso (`TEST-FAKE-TOKEN-123`).
- Los de navegador (`test_t02`, `test_t08`, `test_t09`, `test_qr_real`) usan Playwright y levantan su propio `uvicorn`.

| Script | Qué prueba |
|---|---|
| `test_mega.py`, `test_stock_split.py`, `test_mesas.py` | Pedidos, caja, stock y mesas |
| `test_t01.py` | Cobro QR: body exacto, idempotencia, montos de la base, una order activa, productos |
| `test_t02.py` | Ventana de cobro del mostrador y QR fijo |
| `test_t04_t07.py` | QR fijo (backend) y pedidos: estados, transiciones, devolución de stock |
| `test_t08.py` | Pantalla de Pedidos: polling, avisos, escape de texto, URL pública |
| `test_t09.py` | Menú de mesa sin WhatsApp |
| `test_qr_real.py` | Que los QR se dibujen con la librería real |
