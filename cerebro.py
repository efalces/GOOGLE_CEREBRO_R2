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

    def confirmar(self, señal: dict) -> bool:
        """
        Recibe una señal R2 ya validada y consulta a Claude
        si hay razones adicionales para rechazarla.
        """
        direccion = señal['direccion']

        if direccion == "LONG":
            zona = f"SMA200 ({señal['sma200']:.6f}) < Precio ({señal['precio']:.6f}) < SMA10 ({señal['sma10']:.6f}) ✅ CUMPLIDA"
            condiciones = "SMA200 creciente, RSI(2) < 20, precio entre SMA200 y SMA10, SMA5 > SMA10"
        else:
            zona = f"SMA10 ({señal['sma10']:.6f}) < Precio ({señal['precio']:.6f}) < SMA200 ({señal['sma200']:.6f}) ✅ CUMPLIDA"
            condiciones = "SMA200 decreciente, RSI(2) > 80, precio entre SMA10 y SMA200, SMA5 < SMA10"

        prompt = f"""Eres un trader experto en la estrategia R2 de Larry Connors.

El scanner ya verificó que esta señal cumple TODAS las condiciones técnicas de R2:
- Par: {señal['simbolo']}
- Dirección: {direccion}
- Temporalidad: {señal['temporalidad']}
- RSI(2): {señal['rsi2']:.1f}
- SMA5: {señal['sma5']:.6f}
- Zona de valor: {zona}
- SMA200: {señal['sma200']:.6f}

Las condiciones R2 están cumplidas: {condiciones}.
NO rechaces por condiciones técnicas que ya fueron verificadas.

Tu rol es detectar SOLO razones adicionales para rechazar:
- ¿El RSI(2) es suficientemente extremo? (LONG necesita < 20, SHORT necesita > 80)
- ¿El activo parece muy ilíquido o sospechoso?
- ¿Hay algo inusual que aumente el riesgo?

Si no hay razones adicionales claras para rechazar, confirmá la operación.

Respondé ÚNICAMENTE con JSON válido:
{{"confirmar": true, "razon": "explicación breve"}}
o
{{"confirmar": false, "razon": "explicación breve"}}"""

        try:
            respuesta = self.client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=200,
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