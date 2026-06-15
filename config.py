# ============================================================
# config.py — Parámetros del bot R2 Larry Connors
# ============================================================

import x_claves as CLA

# --- Claves API ---
CLAUDE_API_KEY     = CLA.a_claude
CLAUDE_MODEL   = "claude-haiku-4-5-20251001"
BINANCE_API_KEY    = CLA.a_k
BINANCE_API_SECRET = CLA.a_s
TELEGRAM_TOKEN   = CLA.a_t_t
TELEGRAM_CHAT_ID = CLA.a_t_id

# ============================================================
# config.py — Parámetros del bot. Solo tocás este archivo.
# ===========================================================

# --- Parámetros de operación ---
MONTO_USD          = 250       # Monto por operación en USDT
APALANCAMIENTO     = 1         # Siempre x1

# --- Filtro de mercado ---
VOLUMEN_MINIMO_USD = 5_000_000 # Volumen diario mínimo en USD

# --- Límites del ciclo ---
PERDIDA_MAX_USD    = 100       # El bot se apaga si pierde más de esto
GANANCIA_MAX_USD   = 200       # El bot se apaga si gana más de esto
ESPERA_ENTRE_OPS   = 300       # Segundos entre operaciones
ESPERA_ENTRE_ESCANEOS = 1200   # 20 minutos

# --- Modo ---
TESTNET            = False     # True = dinero ficticio, False = dinero real

# --- Estrategia R2 ---
TEMPORALIDADES     = ["12h","1d","4h"]
RSI_PERIODO        = 2
RSI_LONG           = 20        # RSI < 15 para LONG
RSI_SHORT          = 80        # RSI > 85 para SHORT
SMA_CORTA          = 5         # SMA5
SMA_RAPIDA         = 10        # SMA10
SMA_LENTA          = 200       # SMA200
SMA_PENDIENTE      = 5         # velas atrás para pendiente SMA200
DIST_MINIMA        = 0.01      # distancia mínima precio-SMA10 (1%)

# --- Gestión de riesgo ---
SL_MAX_PCT         = 0.03      # Stop loss máximo fase 1 (3%)
TP_PCT             = 0.04      # Take profit fase 1 (4%)
SL_FASE2_MAX_PCT   = 0.02      # Stop loss máximo fase 2 (2%)
COOLDOWN_PAR_PERDIDA_HORAS = 24 # Cooldown en horas para pares que cerraron en pérdida

# --- Filtros de volatilidad ---
VOLATILIDAD_MAX_24H   = 50.0      # Descartar si el cambio en 24h es superior a ±50%
ATR_DIARIO_MAX_PCT    = 0.25      # Descartar si el ATR diario promedio supera el 25% del precio