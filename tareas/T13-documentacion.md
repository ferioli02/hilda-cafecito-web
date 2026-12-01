# T13: Documentación del proyecto

**Asignada a:** Copilot (modo agente en VS Code)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T12.

## Objetivo

Que el proyecto tenga documentación clara: para usarlo en el café, para entender cómo está hecho y para mostrarlo como portfolio (Lucio quiere trabajar como programador).

## Archivos que podés crear (solo estos, todos nuevos)

- `README.md` (en la raíz)
- `docs/manual-del-panel.md`
- `docs/arquitectura.md`

## Qué hacer

Leé el código (`app/` y `templates/`), `AGENTS.md`, `.env.example` y las fichas de `tareas/` para documentar **lo que existe de verdad**. No inventes funcionalidades. Lo que está en construcción (pagar desde la mesa, publicar en Railway, webhooks) va marcado como **"en desarrollo"**.

1. **`README.md`**, en español, claro y profesional:
   - qué es y qué problema resuelve;
   - funcionalidades;
   - tecnologías y por qué (SQL puro sin ORM, a propósito para aprender);
   - cómo levantarlo en la compu (`python -m uvicorn app.main:app --reload`);
   - variables de entorno (tomadas de `.env.example`);
   - estructura de carpetas;
   - cómo se trabaja con las IAs (`AGENTS.md`, `tareas/` y la auditoría de Claude);
   - links a los otros documentos y a `docs/deploy-railway.md` (puede que todavía no exista).
2. **`docs/manual-del-panel.md`**, para el personal del café, en lenguaje simple y paso a paso: entrar al panel, abrir y cerrar la caja, vender en el mostrador (efectivo y QR de Mercado Pago, y el QR fijo impreso), la pantalla de Pedidos (avisos, estados, cancelar), las mesas (crear, imprimir QR, regenerar un QR perdido), productos y stock, promos, opiniones y equipo.
3. **`docs/arquitectura.md`**:
   - un diagrama `mermaid` de los componentes (navegador del cliente, panel, FastAPI, SQLite, Mercado Pago);
   - diagramas de secuencia de tres flujos: pedido desde la mesa, cobro con QR en el mostrador y pago desde la mesa (en desarrollo);
   - las tablas de la base con sus columnas principales;
   - las decisiones de seguridad (precios recalculados en el servidor, token por mesa, idempotencia, nada de secretos en el código).

**No ejecutes comandos en la terminal:** solo creá los archivos.

## Cómo saber que está bien

- Todo lo que dice la documentación se puede comprobar en el código.
- No cambiaste ni creaste nada fuera de los tres archivos de la lista.

## Resultado

Archivos creados o actualizados:
- `README.md`
- `docs/manual-del-panel.md`
- `docs/arquitectura.md`
- `tareas/T13-documentacion.md`

Qué hice:
- Documenté el objetivo, las funciones existentes, las tecnologías, el inicio local, las variables de `.env.example` y el flujo de trabajo del proyecto.
- Escribí una guía paso a paso para el panel y diagramas de componentes y secuencia, además del resumen de tablas y decisiones de seguridad.
- Marqué Checkout Pro para mesas, webhooks y la guía de Railway como en desarrollo; no edité `app/`, `templates/index.html` ni `docs/deploy-railway.md`.
- No ejecuté comandos ni pruebas de terminal, tal como se indicó; revisé la documentación contra el código leído y las fichas del proyecto.
