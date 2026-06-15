# Plan de Implementación: Filtro de Volatilidad para R2_Google_Cerebro

Este documento detalla el plan para incorporar un **Filtro de Volatilidad de doble capa** en el bot `R2_Google_Cerebro`, con el fin de evitar que la estrategia de reversión a la media (R2) tome activos excesivamente volátiles o en medio de movimientos parabólicos (pump and dump) que representen un riesgo elevado.

---

## Estrategia de Filtrado de Volatilidad

Implementaremos dos filtros complementarios en la etapa de escaneo de mercado:

### 1. Filtro de Volatilidad Inmediata (Cambio 24h)
* **Objetivo**: Evitar activos que estén sufriendo subidas o caídas extremas en el día de hoy debido a noticias, eventos o manipulación.
* **Métrica**: Filtraremos a partir del cambio porcentual de precio de las últimas 24 horas (`priceChangePercent` provisto nativamente por Binance).
* **Parámetro**: `VOLATILIDAD_MAX_24H = 12.0` (porcentaje absoluto). Si un activo subió o cayó más de ±12% en las últimas 24 horas, se descarta.

### 2. Filtro de Volatilidad Histórica (ATR Diario)
* **Objetivo**: Evitar activos que sean estructuralmente muy inestables o de extrema volatilidad constante (ej. memecoins de baja capitalización).
* **Métrica**: Calcularemos el **Average True Range (ATR) de 14 períodos** en velas de **1 día (1d)** y lo normalizaremos frente al precio actual del activo (ATR%).
* **Parámetro**: `ATR_DIARIO_MAX_PCT = 0.08` (8.0% del precio). Si el rango de movimiento diario promedio histórico supera el 8.0%, el activo se descarta del escaneo.

---

## Cambios Propuestos por Componente

### [MODIFY] [config.py](file:///Users/efal/Proyectos/Python/tradeclaude/R2_Google_Cerebro/config.py)
* Añadir las constantes de configuración:
  ```python
  # --- Filtros de volatilidad ---
  VOLATILIDAD_MAX_24H   = 12.0      # Descartar si el cambio en 24h es superior a ±12%
  ATR_DIARIO_MAX_PCT    = 0.08      # Descartar si el ATR diario promedio supera el 8% del precio
  ```

### [MODIFY] [scanner.py](file:///Users/efal/Proyectos/Python/tradeclaude/R2_Google_Cerebro/scanner.py)
* **Importar los parámetros**: Actualizar la importación de config para incluir `VOLATILIDAD_MAX_24H` y `ATR_DIARIO_MAX_PCT`.
* **Filtrar por Cambio 24h**: En el bucle de tickers de `buscar_oportunidad()`, leer `priceChangePercent` y descartar si el valor absoluto es mayor a `VOLATILIDAD_MAX_24H`.
* **Filtrar por ATR Diario**: Añadir el método `_validar_volatilidad_atr(simbolo)` que consulte klines de 1d en Binance, calcule el ATR(14) usando `tulipy` y descarte el par si supera `ATR_DIARIO_MAX_PCT` antes de iniciar la evaluación detallada de temporalidades.

---

## Plan de Verificación

### Pruebas Automatizadas
* Creación de un script `test_r2_volatilidad.py` en `scratch` que consulte klines históricos de activos conocidos por ser muy volátiles (ej. memecoins populares en Binance) y verifique si el filtro de volatilidad los descarta correctamente de acuerdo con los umbrales configurados.

### Verificación Manual
* Ejecutar el escáner del bot R2_Google_Cerebro y corroborar en la salida de consola que los activos que superen los umbrales sean descartados con un mensaje explícito: `⏸️  [Símbolo] descartado por volatilidad histórica alta (ATR diario)` o `descartado por cambio de 24h extremo`.
