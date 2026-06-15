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
    SMA_CORTA, SMA_RAPIDA, SMA_LENTA, SMA_PENDIENTE, DIST_MINIMA,
    VOLATILIDAD_MAX_24H, ATR_DIARIO_MAX_PCT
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
        print("📡 Escaneando mercado R2 de forma independiente por par...")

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
                    # --- Filtro de Volatilidad Inmediata (Cambio 24h) ---
                    cambio_24h = abs(float(ticker.get("priceChangePercent", 0)))
                    if cambio_24h > VOLATILIDAD_MAX_24H:
                        continue
                    pares.append(simbolo)
            except:
                continue

        print(f"✅ Pares con volumen > ${VOLUMEN_MINIMO_USD:,.0f} y cambio < {VOLATILIDAD_MAX_24H}%: {len(pares)}")

        for simbolo in pares:
            # --- Filtro de Volatilidad Histórica (ATR Diario) ---
            if not self._validar_volatilidad_atr(simbolo):
                print(f"⏸️  {simbolo} descartado por volatilidad histórica alta (ATR diario).")
                continue

            # --- Filtro de Pérdida Reciente (Cooldown) ---
            if not self._validar_cooldown_perdida(simbolo):
                continue

            for temporalidad in TEMPORALIDADES:
                señal = self._evaluar_r2(simbolo, temporalidad, sesgo="AMBOS")
                if señal:
                    print(f"🎯 Señal encontrada: {señal['direccion']} en {simbolo} ({temporalidad})")
                    return señal

        print("⏸️  Sin señales R2 en este ciclo.")
        return None

    def _validar_volatilidad_atr(self, simbolo: str) -> bool:
        try:
            velas_1d = self.client.klines(symbol=simbolo, interval="1d", limit=30)
            if len(velas_1d) < 20:
                return False

            altos = np.array([float(v[2]) for v in velas_1d])
            bajos = np.array([float(v[3]) for v in velas_1d])
            cierres = np.array([float(v[4]) for v in velas_1d])

            atr = ti.atr(altos, bajos, cierres, 14)
            if len(atr) > 0:
                atr_actual = float(atr[-1])
                precio_actual = cierres[-1]
                atr_pct = atr_actual / precio_actual
                
                if atr_pct > ATR_DIARIO_MAX_PCT:
                    return False
            return True
        except Exception as e:
            return True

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

    def _validar_cooldown_perdida(self, simbolo: str) -> bool:
        from config import COOLDOWN_PAR_PERDIDA_HORAS
        import os
        import json
        from datetime import datetime
        
        log_file = "operaciones_r2.json"
        if not os.path.exists(log_file):
            return True
            
        try:
            with open(log_file, "r") as f:
                historial = json.load(f)
        except:
            return True
            
        ops_simbolo = [op for op in historial if op.get("simbolo") == simbolo]
        if not ops_simbolo:
            return True
            
        ultima_op = ops_simbolo[-1]
        pnl = ultima_op.get("pnl", 0.0)
        if pnl >= 0:
            return True
            
        fecha_str = ultima_op.get("fecha")
        if not fecha_str:
            return True
            
        try:
            fecha_cierre = datetime.strptime(fecha_str, "%Y-%m-%d %H:%M:%S")
            horas_transcurridas = (datetime.now() - fecha_cierre).total_seconds() / 3600.0
            if horas_transcurridas < COOLDOWN_PAR_PERDIDA_HORAS:
                horas_restantes = COOLDOWN_PAR_PERDIDA_HORAS - horas_transcurridas
                print(f"⏸️  {simbolo} descartado por pérdida reciente. Cooldown activo (faltan {horas_restantes:.1f} horas).")
                return False
        except Exception as e:
            print(f"⚠️ Error verificando cooldown de pérdida para {simbolo}: {e}")
            
        return True