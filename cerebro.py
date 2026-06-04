# ============================================================
# cerebro.py — Filtro de confirmación y análisis de mercado
# ============================================================

import json
import anthropic
from config import CLAUDE_API_KEY, CLAUDE_MODEL


class Cerebro:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=CLAUDE_API_KEY)

    def analizar_mercado(self, datos_btc: dict) -> str:
        """
        Analiza BTC como referencia del mercado general de manera matemática y local.
        Retorna 'ALCISTA', 'BAJISTA' o 'LATERAL'.
        """
        if not datos_btc:
            return "LATERAL"
        
        try:
            precio = datos_btc.get("precio", 0.0)
            ema20 = datos_btc.get("ema20", 0.0)
            ema50 = datos_btc.get("ema50", 0.0)
            sma200 = datos_btc.get("sma200", 0.0)
            rsi14 = datos_btc.get("rsi14", 50.0)

            # Reglas deterministas locales:
            # - ALCISTA: EMA20 > EMA50, precio sobre SMA200, RSI > 50
            # - BAJISTA: EMA20 < EMA50, precio bajo SMA200, RSI < 50
            # - LATERAL: cualquier otra condición
            if ema20 > ema50 and precio > sma200 and rsi14 > 50:
                sesgo = "ALCISTA"
                razon = "Cálculo local: EMA20 > EMA50, precio > SMA200 y RSI > 50"
            elif ema20 < ema50 and precio < sma200 and rsi14 < 50:
                sesgo = "BAJISTA"
                razon = "Cálculo local: EMA20 < EMA50, precio < SMA200 y RSI < 50"
            else:
                sesgo = "LATERAL"
                razon = "Cálculo local: condiciones mixtas o laterales"

            print(f"🌍 Mercado: {sesgo} — {razon}")
            return sesgo
        except Exception as e:
            print(f"⚠️ Error analizando mercado localmente: {e} — asumiendo LATERAL")
            return "LATERAL"

    def confirmar(self, señal: dict, datos_contexto: dict = None) -> bool:
        """
        Recibe una señal R2 ya validada y consulta a Claude
        si hay razones adicionales para rechazarla basándose en análisis técnico y derivados.
        """
        direccion = señal['direccion']

        if direccion == "LONG":
            zona = f"SMA200 ({señal['sma200']:.6f}) < Precio ({señal['precio']:.6f}) < SMA10 ({señal['sma10']:.6f}) ✅ CUMPLIDA"
            condiciones = "SMA200 creciente, RSI(2) < 20, precio entre SMA200 y SMA10, SMA5 > SMA10"
        else:
            zona = f"SMA10 ({señal['sma10']:.6f}) < Precio ({señal['precio']:.6f}) < SMA200 ({señal['sma200']:.6f}) ✅ CUMPLIDA"
            condiciones = "SMA200 decreciente, RSI(2) > 80, precio entre SMA10 y SMA200, SMA5 < SMA10"

        contexto_str = ""
        if datos_contexto:
            velas_recientes_str = "\n".join([f"    Vela: {v}" for v in datos_contexto.get("velas_recientes", [])])
            contexto_str = f"""
DATOS DE CONTEXTO Y DERIVADOS (Binance Futures):
- Precio Actual: {datos_contexto.get('precio_actual', 'N/A')}
- Tasa de Financiación (Funding Rate): {datos_contexto.get('funding_rate', 0.0):.6f}% (la tasa cobrada/pagada cada 8h en futuros)
- Interés Abierto (Open Interest): {datos_contexto.get('open_interest', 'N/A')} (volumen de contratos activos)
- Cambio de Interés Abierto (24h): {datos_contexto.get('cambio_oi_24h', 0.0):.2f}%
- Ratio Long/Short de Cuentas Principales (Top Traders): {datos_contexto.get('long_short_ratio', 'N/A')}
- Estructura de Precios Reciente (Últimas Velas 4h):
{velas_recientes_str}
- RSI Semanal/Diario de BTC/Activo: RSI(14) 1d = {datos_contexto.get('rsi_1d', 'N/A')}, RSI(14) 4h = {datos_contexto.get('rsi_4h', 'N/A')}
"""

        prompt = f"""Eres un trader experto en la estrategia R2 de Larry Connors y especialista en el mercado de derivados de Binance.

El scanner ya verificó que esta señal cumple TODAS las condiciones técnicas de R2:
- Par: {señal['simbolo']}
- Dirección: {direccion}
- Temporalidad: {señal['temporalidad']}
- RSI(2): {señal['rsi2']:.1f}
- SMA5: {señal['sma5']:.6f}
- Zona de valor: {zona}
- SMA200: {señal['sma200']:.6f}

Las condiciones R2 están cumplidas: {condiciones}.
NO rechaces por condiciones técnicas básicas que ya fueron verificadas.
{contexto_str}
Tu rol es evaluar el contexto general y detectar razones adicionales de PESO para RECHAZAR la operación:
1. ¿El activo muestra signos de iliquidez o manipulación (volumen atípico)?
2. ¿Hay riesgo de 'liquidation squeeze'? (Ejemplo: Funding Rate extrema > 0.05% para LONG indica exceso de optimismo con riesgo de caída abrupta por liquidaciones; o < -0.05% para SHORT).
3. ¿El movimiento tiene participación real? (Ejemplo: Un precio al alza con interés abierto cayendo rápido indica 'short squeeze' temporal y no compras genuinas, por lo que es frágil).
4. ¿Los traders principales están fuertemente posicionados en sentido contrario a la señal (Ratio Long/Short conflictivo)?

Si no hay anomalías críticas o razones claras de riesgo sistémico en los derivados que invaliden la confluencia, confirma la operación.

Respondé ÚNICAMENTE con JSON válido:
{{"confirmar": true, "razon": "explicación breve"}}
o
{{"confirmar": false, "razon": "explicación breve"}}"""

        try:
            respuesta = self.client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=250,
                messages=[{"role": "user", "content": prompt}]
            )
            texto = respuesta.content[0].text.strip()
            
            # Extracción robusta del JSON entre las llaves { }
            inicio = texto.find("{")
            fin = texto.rfind("}")
            if inicio != -1 and fin != -1 and fin > inicio:
                texto_json = texto[inicio:fin+1]
            else:
                texto_json = texto
                
            decision = json.loads(texto_json)

            confirma = decision.get("confirmar", False)
            razon    = decision.get("razon", "")

            if confirma:
                print(f"🧠 Claude: ✅ Confirma — {razon}")
            else:
                print(f"🧠 Claude: ❌ Rechaza — {razon}")

            return confirma

        except Exception as e:
            print(f"⚠️ Error consultando Claude: {e} — dejando pasar la señal")
            return True