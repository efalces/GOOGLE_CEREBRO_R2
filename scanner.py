# ============================================================
# scanner.py — Escanea pares con volumen > $5M y evalúa
#              la estrategia R2 de Larry Connors.
# ============================================================

import tulipy as ti
import numpy as np
from binance.um_futures import UMFutures
from config import (
    VOLUMEN_MINIMO_USD, TEMPORALIDADES,
    RSI_PERIODO, RSI_LONG, RSI_SHORT,
    SMA_CORTA, SMA_RAPIDA, SMA_LENTA, SMA_PENDIENTE, DIST_MINIMA
)


class Scanner:
    def __init__(self, client: UMFutures, cerebro):
        self.client  = client
        self.cerebro = cerebro

    def obtener_datos_btc(self) -> dict:
        try:
            velas   = self.client.klines(symbol="BTCUSDT", interval="12h", limit=230)
            cierres = np.array([float(v[4]) for v in velas])
            ticker  = self.client.ticker_24hr_price_change(symbol="BTCUSDT")
            return {
                "precio":     float(cierres[-1]),
                "ema20":      float(ti.ema(cierres, 20)[-1]),
                "ema50":      float(ti.ema(cierres, 50)[-1]),
                "sma200":     float(ti.sma(cierres, 200)[-1]),
                "rsi14":      float(ti.rsi(cierres, 14)[-1]),
                "cambio_24h": float(ticker.get("priceChangePercent", 0)),
            }
        except Exception as e:
            print(f"⚠️ Error obteniendo datos BTC: {e}")
            return {}

    def buscar_oportunidad(self, sesgo: str = None) -> dict:
        datos_btc = self.obtener_datos_btc()
        if sesgo is None:
            sesgo = self.cerebro.analizar_mercado(datos_btc) if datos_btc else "LATERAL"

        if sesgo == "LATERAL":
            print("⏸️  Mercado LATERAL — no se opera.")
            return None

        print(f"📡 Escaneando mercado R2 (sesgo: {sesgo})...")

        try:
            tickers = self.client.ticker_24hr_price_change()
        except Exception as e:
            print(f"❌ Error obteniendo tickers: {e}")
            return None

        pares = []
        for ticker in tickers:
            simbolo = ticker.get("symbol", "")
            if not simbolo.endswith("USDT"):
                continue
            try:
                volumen = float(ticker.get("quoteVolume", 0))
                if volumen >= VOLUMEN_MINIMO_USD:
                    pares.append(simbolo)
            except:
                continue

        print(f"✅ Pares con volumen > ${VOLUMEN_MINIMO_USD:,.0f}: {len(pares)}")

        for simbolo in pares:
            for temporalidad in TEMPORALIDADES:
                señal = self._evaluar_r2(simbolo, temporalidad, sesgo)
                if señal:
                    print(f"🎯 Señal encontrada: {señal['direccion']} en {simbolo} ({temporalidad})")
                    return señal

        print("⏸️  Sin señales R2 en este ciclo.")
        return None

    def _evaluar_r2(self, simbolo: str, temporalidad: str, sesgo: str) -> dict:
        try:
            velas = self.client.klines(symbol=simbolo, interval=temporalidad, limit=230)
            if len(velas) < 230:
                return None

            cierres       = np.array([float(v[4]) for v in velas])
            precio_actual = cierres[-1]

            sma5   = ti.sma(cierres, SMA_CORTA)
            sma10  = ti.sma(cierres, SMA_RAPIDA)
            sma200 = ti.sma(cierres, SMA_LENTA)
            rsi2   = ti.rsi(cierres, RSI_PERIODO)

            sma5_actual   = float(sma5[-1])
            sma10_actual  = float(sma10[-1])
            sma200_actual = float(sma200[-1])
            rsi2_actual   = float(rsi2[-1])
            rsi2_subiendo = float(rsi2[-1]) > float(rsi2[-2])
            rsi2_bajando = float(rsi2[-1]) < float(rsi2[-2])

            # Confirmación SMA10 en 1h
            try:
                velas_1h = self.client.klines(symbol=simbolo, interval="1h", limit=20)
                cierres_1h = np.array([float(v[4]) for v in velas_1h])
                sma10_1h = ti.sma(cierres_1h, SMA_RAPIDA)
                sma10_bajando = float(sma10_1h[-2]) < float(sma10_1h[-3]) < float(sma10_1h[-4])
                sma10_subiendo = float(sma10_1h[-2]) > float(sma10_1h[-3]) > float(sma10_1h[-4])
            except Exception as e:
                print(f"⚠️ Error calculando SMA10 1h para {simbolo}: {e}")
                sma10_bajando = False
                sma10_subiendo = False

            # Pendiente SMA200
            if len(sma200) < SMA_PENDIENTE:
                return None
            pendiente_sma200 = float(sma200[-1]) - float(sma200[-SMA_PENDIENTE])

            # Distancia precio-SMA10
            distancia = abs(sma10_actual - precio_actual) / precio_actual
            if distancia < DIST_MINIMA:
                return None

            # --- LONG ---
            if sesgo in ("ALCISTA", "AMBOS"):
                if (
                    pendiente_sma200 > 0 and
                    rsi2_actual < RSI_LONG and
                    sma200_actual < precio_actual < sma10_actual and
                    sma10_subiendo and
                    rsi2_subiendo
                ):
                    return {
                        "simbolo": simbolo,
                        "temporalidad": temporalidad,
                        "direccion": "LONG",
                        "precio": precio_actual,
                        "sma5": sma5_actual,
                        "sma10": sma10_actual,
                        "sma200": sma200_actual,
                        "rsi2": rsi2_actual,
                        "distancia": distancia,
                        "sma10_1h_2": float(sma10_1h[-2]),
                        "sma10_1h_3": float(sma10_1h[-3]),
                        "sma10_1h_4": float(sma10_1h[-4]),
                    }

            # --- SHORT ---
            if sesgo in ("BAJISTA", "AMBOS"):
                if (
                    pendiente_sma200 < 0 and
                    rsi2_actual > RSI_SHORT and
                    sma10_actual < precio_actual < sma200_actual and
                    sma10_bajando and
                    rsi2_bajando                # ← agregar
                ):
                    return {
                        "simbolo": simbolo,
                        "temporalidad": temporalidad,
                        "direccion": "SHORT",
                        "precio": precio_actual,
                        "sma5": sma5_actual,
                        "sma10": sma10_actual,
                        "sma200": sma200_actual,
                        "rsi2": rsi2_actual,
                        "distancia": distancia,
                        "sma10_1h_2": float(sma10_1h[-2]),
                        "sma10_1h_3": float(sma10_1h[-3]),
                        "sma10_1h_4": float(sma10_1h[-4]),
                    }

        except Exception as e:
            print(f"⚠️ Error evaluando {simbolo} {temporalidad}: {e}")
            return None

        return None