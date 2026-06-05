# 🤖 Bot de Trading Cuantitativo R2 (Larry Connors) — Versión Cerebro & Derivados

Este bot es un sistema de trading automatizado de futuros de criptomonedas ejecutado en **Binance Futures (USDS-M)**. Implementa una versión optimizada de la estrategia **R2 (basada en el RSI de 2 períodos) de Larry Connors**, enriquecida con análisis matemático local y un filtro de riesgo avanzado por Inteligencia Artificial (**Claude 3.5 Haiku**) alimentado con datos reales del mercado de derivados.

El código se encuentra organizado en la carpeta `/Users/efal/Proyectos/Python/tradeclaude/R2_Google_Cerebro`.

---

## 📋 Arquitectura de Módulos

El bot está diseñado de forma modular para separar responsabilidades y facilitar su mantenimiento:

*   **`main.py`**: El ciclo principal de ejecución del bot. Se encarga de coordinar los módulos, realizar el escaneo periódico, validar las restricciones generales de ganancias/pérdidas del día, reconstruir el estado de la posición en caso de reinicio y mantener la ejecución viva con resiliencia ante errores de red.
*   **`config.py`**: Contiene todos los parámetros modificables del bot (monto por operación, apalancamiento, límites de pérdidas diarias, coeficientes de indicadores, etc.).
*   **`scanner.py`**: Escanea todos los pares de Binance Futures que cumplan con un volumen mínimo diario (>$5M USD). Evalúa matemáticamente las condiciones de la estrategia R2 y genera una señal candidata.
*   **`contexto.py`**: El proveedor de datos de derivados. Consulta en tiempo real la API de Binance Futures para recopilar el Funding Rate, el Open Interest (y su cambio en 24h), el ratio Long/Short de Top Traders y el historial de volumen/precios multitemporal.
*   **`cerebro.py`**: El motor de decisión de IA. Contiene:
    1.  *Análisis de tendencia BTC local:* Evalúa matemáticamente en Python (sin costo de API) el sesgo general del mercado (`ALCISTA`, `BAJISTA` o `LATERAL`).
    2.  *Confirmación con Claude:* Recibe la señal del scanner y los datos de derivados de `contexto.py` y consulta a Claude para que decida si confirma o rechaza la operación basándose en el análisis de riesgo institucional y apalancamiento.
*   **`orden.py`**: Gestiona la apertura y cierre de órdenes a mercado en Binance, calculando los tamaños del lote según la precisión del par. Contiene una lógica avanzada que interroga por ID de orden (`orderId`) para evitar el error de latencia (race condition) al registrar precios de salida. También evalúa las condiciones de salida en tiempo real.
*   **`logger.py`**: Registra en un archivo JSON local (`operaciones_r2.json`) los detalles y el P&L real de cada transacción para llevar las estadísticas.
*   **`telegram_bot.py`**: Módulo auxiliar para enviar notificaciones push en tiempo real a tu celular sobre aperturas, cierres de operaciones y alertas críticas del sistema.

---

## 🎯 Condiciones de Entrada

Para que el bot abra una operación, deben cumplirse consecutivamente las siguientes tres capas de filtros:

### Capa 1: Filtro de Mercado (Scanner)
El activo debe cotizar en Binance Futures contra USDT y haber movido al menos **$5,000,000 USD** de volumen en las últimas 24 horas.

### Capa 2: Confluencia Técnica R2
*   **Tendencia Macro (BTC):** El mercado general de BTC no debe estar en rango `LATERAL`. Debe ser `ALCISTA` (para buscar LONGs) o `BAJISTA` (para buscar SHORTs), evaluado matemáticamente en base a:
    *   *ALCISTA:* `EMA20 > EMA50` AND `Precio > SMA200` AND `RSI(14) > 50`
    *   *BAJISTA:* `EMA20 < EMA50` AND `Precio < SMA200` AND `RSI(14) < 50`
*   **Para compras (LONG):**
    1.  La media móvil lenta de 200 períodos (`SMA200`) del par debe estar inclinada al alza en las últimas **5 velas** (`SMA_PENDIENTE = 5`).
    2.  El precio actual debe estar por encima de la `SMA200` pero por debajo de la `SMA10` (zona de descuento).
    3.  El `RSI(2)` debe estar extremadamente sobrevendido (`< 20`) y subiendo con respecto a la vela anterior.
    4.  El precio actual debe estar al menos a un 1% de distancia de la `SMA10`.
    5.  **Filtro horario de confluencia:** La `SMA10` en gráfico de 1 hora debe estar subiendo con respecto a la hora anterior (`sma10[-2] > sma10[-3]`).
*   **Para ventas (SHORT):**
    1.  La `SMA200` del par debe estar inclinada a la baja en las últimas **5 velas**.
    2.  El precio actual debe estar por debajo de la `SMA200` pero por encima de la `SMA10` (zona de premium).
    3.  El `RSI(2)` debe estar extremadamente sobrecomprado (`> 80`) y bajando con respecto a la vela anterior.
    4.  El precio actual debe estar al menos a un 1% de distancia de la `SMA10`.
    5.  **Filtro horario de confluencia:** La `SMA10` en gráfico de 1 hora debe estar bajando con respecto a la hora anterior (`sma10[-2] < sma10[-3]`).

### Capa 3: Filtro de Riesgo por IA (Claude)
El bot envía a Claude los datos técnicos y las métricas de futuros del activo. Claude evalúa y **rechaza** si encuentra anomalías críticas de apalancamiento:
*   *Tasa de Financiación (Funding Rate) extrema:* Rechaza si es `> 0.05%` para LONG o `< -0.05%` para SHORT (indica acumulación excesiva de minoristas apalancados propensos a ser liquidados en cascada).
*   *Divergencia de Interés Abierto (OI):* Rechaza si la ruptura de precio ocurre mientras el OI cae rápidamente (indica debilidad del movimiento o simple cobertura temporal de cortos).
*   *Posicionamiento Opuesto:* Rechaza si los traders principales en Binance están posicionados de manera opuesta al sentido de nuestra señal (ej: Top Traders con ratio Long/Short < 0.6 cuando queremos comprar LONG).

---

## 🚪 Condiciones de Salida (Gestión de Riesgo en Dos Fases)

Una vez abierta la operación, el bot evalúa la salida de forma dinámica en dos fases distintas para proteger el capital y maximizar el rendimiento:

```mermaid
graph TD
    A[Apertura de Posición] --> B(Fase 1: Protección Inicial)
    B -->|Toca Stop Loss o Take Profit 4%| C[Cerrar Posición]
    B -->|Precio cruza SMA10| D{Evaluar Diferencial SMA5 - SMA10}
    D -->|< 1% de diferencia (Impulso Débil)| E[Cerrar Posición: SMA10_CLOSE]
    D -->|>= 1% de diferencia (Impulso Fuerte)| F(Fase 2: Trailing Stop)
    F -->|Precio cruza en contra SMA5| G[Cerrar Posición: SMA5]
    F -->|Toca Stop Loss Ajustado F2| H[Cerrar Posición: SL_F2]
```

### Fase 1: Protección Inicial
El bot entra en Fase 1 buscando que el precio regrese a su media móvil rápida (`SMA10`):
*   **Stop Loss (SL):** Se calcula inicialmente según la distancia del precio a la `SMA10` al momento de entrar, con un límite máximo del 10% (`SL_MAX_PCT = 0.1`).
*   **Take Profit (TP):** Un límite fijo de toma de ganancias al **4%** (`TP_PCT = 0.04`).
*   **Transición a Fase 2 / Cierre en SMA10:** Cuando el precio cruza la `SMA10` (`precio >= sma10` para LONG; `precio <= sma10` para SHORT), el bot evalúa la distancia porcentual entre la `SMA5` y la `SMA10`:
    *   **Impulso Débil (Diferencia < 1%):** El bot asume que el cruce no tiene fuerza y **cierra la operación de inmediato** con el motivo `SMA10_CLOSE` para asegurar la ganancia del movimiento.
    *   **Impulso Fuerte (Diferencia >= 1%):** El bot asume que el movimiento tiene fuerza tendencial. **Activa la Fase 2** fijando un nuevo stop loss de seguridad (`sl_fase2`) a una distancia saludable de protección de entre el 1% y el 2% por debajo de la `SMA10` (para LONG) o por encima (para SHORT).

### Fase 2: Trailing Stop y Acompañamiento
El bot permite que la operación corra libremente acompañando la tendencia de corto plazo:
*   **Salida por Stop Loss Ajustado:** La operación se cierra si el precio retrocede y golpea el nivel de seguridad establecido en la transición (`sl_fase2`).
*   **Salida por cruce de SMA5:** La operación se cierra si el precio cruza en contra la media móvil ultra rápida de 5 períodos (`SMA5`), asumiendo que la tendencia de corto plazo ha finalizado:
    *   *LONG:* Cierra si `precio_actual <= sma5_actual`
    *   *SHORT:* Cierra si `precio_actual >= sma5_actual`
