# Walkthrough — Implementación R2_Google_Cerebro & Wyckoff

Hemos completado la integración de métricas de derivados en la toma de decisiones de Claude y la implementación del aislamiento de posiciones para compatibilidad multi-bot dentro de las carpetas `R2_Google_Cerebro` y `WYCKOFF`.

## Cambios Implementados

### 1. Bot R2 - Cerebro (`R2_Google_Cerebro`)
- **Inyección de Contexto (`cerebro.py`):** Modificamos el método `confirmar` para inyectar métricas de derivados en el prompt enviado a Claude.
- **Aislamiento de Posición (`main.py`):**
  - Modificamos el **PASO 1.5** para filtrar la posición de Binance por símbolo y dirección (soportando One-way y Hedge).
  - Si la cantidad en Binance es mayor, la ignora. Si es menor (cierres parciales), la sincroniza a la baja.
  - Añadimos la importación de `json` que faltaba al inicio.

### 2. Bot Wyckoff (`WYCKOFF`)
- **Aislamiento de Posición (`main.py`):**
  - Modificamos el **PASO 2.1** para seguir el mismo concepto de aislamiento con `cantidad_restante`.
  - El bot busca su posición filtrada por símbolo y dirección esperada. Ignora excedentes de Binance (abiertos por otros bots) y solo sincroniza cantidades a la baja en caso de reducción parcial.
- **Remoción de Verificación de Colisión (`main.py`):**
  - Removimos la verificación en el **PASO 5** que cancelaba la entrada del bot si detectaba que ya había una posición de Binance activa en el par a operar. Esto permite que el bot abra y siga su propia operación, incluso si ya existe otra.

### 3. Ajuste de Filtros de Volatilidad y Gestión de Riesgo
- **Perfil Altamente Agresivo Configurado (`config.py`):** Ante la escasez de entradas con límites más ajustados, se migró a un perfil altamente agresivo para flexibilizar la selección de altcoins volátiles:
  - `VOLATILIDAD_MAX_24H` se incrementó a `50.0` (50%).
  - `ATR_DIARIO_MAX_PCT` se incrementó a `0.25` (25%).
- **Límite de Stop Loss Ampliado (`R2_Google_Cerebro/config.py`):**
  - `SL_MAX_PCT` se incrementó a `0.20` (20%) para permitir un margen de fluctuación mayor en la Fase 1 de la estrategia R2.

---

## Verificación y Simulación de Escenarios

### 1. Criterio de Decisión de Claude (R2)
*   **Escenario 1 (Saludable - Confirmado):** Claude validó y confirmó la operación al ver métricas de futuros saludables.
*   **Escenario 2 (Riesgo - Rechazado):** Claude rechazó con éxito al detectar anomalías críticas de apalancamiento (funding rate extrema y desinterés).

### 2. Pruebas de Sincronización y Aislamiento de Posiciones (R2 & Wyckoff)
Ejecutamos tests unitarios con mocks de datos de Binance para ambos bots obteniendo resultados exitosos:
*   **Coincidencia perfecta:** Operación normal de seguimiento de posición.
*   **Caso de excedente (Multi-Bot):** Ambos bots ignoran cantidades excedentes que pertenezcan a otros bots en el mismo token, manteniendo su tracking local intacto.
*   **Caso de reducción parcial:** Ambos bots sincronizan la cantidad local a la baja si se produce un cierre parcial, permitiendo cierres finales exactos.
*   **Caso de posición cerrada/revertida:** Se limpia el estado local y se remueve el archivo JSON correspondiente para retomar el escaneo.

> [!NOTE]
> Todos los cambios han sido validados y los archivos de configuración actualizados.
