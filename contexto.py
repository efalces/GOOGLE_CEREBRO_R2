# ============================================================
# contexto.py — Obtiene métricas avanzadas y datos de futuros
# ============================================================

import time
import numpy as np
import tulipy as ti
from binance.um_futures import UMFutures

class ProveedorContexto:
    def __init__(self, client: UMFutures):
        self.client = client

    def obtener_contexto_mercado(self, simbolo="BTCUSDT") -> dict:
        """
        Recopila toda la información de contexto de un par (multitemporal y derivados)
        para alimentar el prompt de Claude.
        """
        contexto = {}
        
        try:
            # 1. Datos Multitemporales (1d y 4h)
            velas_1d = self.client.klines(symbol=simbolo, interval="1d", limit=100)
            velas_4h = self.client.klines(symbol=simbolo, interval="4h", limit=100)
            
            cierres_1d = np.array([float(v[4]) for v in velas_1d])
            cierres_4h = np.array([float(v[4]) for v in velas_4h])
            
            contexto["precio_actual"] = float(cierres_4h[-1])
            contexto["sma200_1d"] = float(ti.sma(cierres_1d, 50)[-1]) # Usamos 50 periodos o 200 según la configuración
            contexto["rsi_1d"] = float(ti.rsi(cierres_1d, 14)[-1])
            contexto["rsi_4h"] = float(ti.rsi(cierres_4h, 14)[-1])
            
            # Guardamos las últimas 5 velas de 4h en formato simplificado
            velas_recientes = []
            for v in velas_4h[-5:]:
                velas_recientes.append({
                    "cierre": float(v[4]),
                    "alto": float(v[2]),
                    "bajo": float(v[3]),
                    "volumen": float(v[5])
                })
            contexto["velas_recientes"] = velas_recientes

            # 2. Tasa de Financiación (Funding Rate) y Precio de Marca
            datos_marca = self.client.mark_price(symbol=simbolo)
            # La tasa viene en string decimal, la multiplicamos por 100 para tener el porcentaje
            contexto["funding_rate"] = float(datos_marca.get("lastFundingRate", 0)) * 100

            # 3. Interés Abierto (Open Interest) actual e histórico
            oi_actual_data = self.client.open_interest(symbol=simbolo)
            oi_actual = float(oi_actual_data.get("openInterest", 0))
            contexto["open_interest"] = oi_actual

            # Historial de Open Interest de las últimas 24 horas
            oi_hist = self.client.open_interest_hist(symbol=simbolo, period="1h", limit=24)
            if len(oi_hist) >= 24:
                oi_hace_24h = float(oi_hist[0].get("sumOpenInterestValue", 0))
                oi_ahora = float(oi_hist[-1].get("sumOpenInterestValue", 0))
                contexto["cambio_oi_24h"] = ((oi_ahora - oi_hace_24h) / oi_hace_24h) * 100
            else:
                contexto["cambio_oi_24h"] = 0.0

            # 4. Long/Short Ratio de cuentas principales (Top Traders)
            ls_ratio = self.client.long_short_account_ratio(symbol=simbolo, period="1h", limit=1)
            if ls_ratio:
                contexto["long_short_ratio"] = float(ls_ratio[0].get("longShortRatio", 1.0))
            else:
                contexto["long_short_ratio"] = 1.0

        except Exception as e:
            print(f"⚠️ Error recopilando contexto para {simbolo}: {e}")
            
        return contexto
