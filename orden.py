# ============================================================
# orden.py — Sin SL/TP en Binance. El bot los maneja por código.
#            Con salida en dos fases (Fase 1: SL/TP, Fase 2: SMA5)
# ============================================================

import time
import numpy as np
import tulipy as ti
from binance.um_futures import UMFutures
from config import (
    MONTO_USD, APALANCAMIENTO,
    SMA_RAPIDA, SMA_CORTA, SMA_LENTA,
    SL_FASE2_MAX_PCT
)


class Orden:
    def __init__(self, client: UMFutures):
        self.client = client

    def configurar_par(self, simbolo: str):
        try:
            self.client.change_leverage(symbol=simbolo, leverage=APALANCAMIENTO)
            print(f"✅ Apalancamiento x{APALANCAMIENTO} en {simbolo}")
        except Exception as e:
            print(f"⚠️ Aviso apalancamiento: {e}")

    def obtener_cantidad(self, simbolo: str, precio: float) -> float:
        try:
            info = self.client.exchange_info()
            for s in info["symbols"]:
                if s["symbol"] == simbolo:
                    for f in s["filters"]:
                        if f["filterType"] == "LOT_SIZE":
                            step = float(f["stepSize"])
                            cantidad = MONTO_USD / precio
                            cantidad = round(cantidad - (cantidad % step), 8)
                            return cantidad
        except:
            pass
        return round(MONTO_USD / precio, 3)

    def abrir(self, simbolo: str, direccion: str) -> dict:
        self.configurar_par(simbolo)
        try:
            precio_actual = float(self.client.ticker_price(symbol=simbolo)["price"])
            cantidad = self.obtener_cantidad(simbolo, precio_actual)
            side = "BUY" if direccion == "LONG" else "SELL"

            orden = self.client.new_order(
                symbol=simbolo,
                side=side,
                type="MARKET",
                quantity=cantidad
            )

            precio_real = precio_actual
            if orden.get("avgPrice") and float(orden["avgPrice"]) > 0:
                precio_real = float(orden["avgPrice"])
            elif orden.get("fills"):
                precio_real = float(orden["fills"][0]["price"])

            print(f"✅ Orden abierta: {direccion} {cantidad} {simbolo} @ {precio_real}")

            return {
                "simbolo":        simbolo,
                "direccion":      direccion,
                "cantidad":       cantidad,
                "precio_entrada": precio_real,
                "timestamp":      time.time(),
                "fase":           1,
                "sl_fase2":       None,
                "sma5_ref":       None,
            }

        except Exception as e:
            if "-4411" in str(e) or "TradFi-Perps" in str(e):
                print(f"⚠️ {simbolo} omitido porque requiere firmar el acuerdo de TradFi-Perps en Binance.")
            else:
                print(f"❌ Error abriendo orden: {e}")
            return None

    def cerrar(self, posicion: dict) -> float:
        simbolo = posicion["simbolo"]
        direccion = posicion["direccion"]
        cantidad = posicion["cantidad"]
        precio_entrada = posicion["precio_entrada"]

        side = "SELL" if direccion == "LONG" else "BUY"

        try:
            orden = self.client.new_order(
                symbol=simbolo,
                side=side,
                type="MARKET",
                quantity=cantidad,
                reduceOnly=True
            )
            
            order_id = orden.get("orderId")
            precio_salida = 0.0
            if orden.get("avgPrice") and float(orden["avgPrice"]) > 0:
                precio_salida = float(orden["avgPrice"])
            elif orden.get("fills"):
                precio_salida = float(orden["fills"][0]["price"])

            # 1. Si el precio es 0 y tenemos un orderId, consultamos el estado detallado de esa orden
            if precio_salida == 0 and order_id:
                try:
                    time.sleep(0.5)  # Espera corta para permitir el fill completo en el engine
                    ord_info = self.client.get_order(symbol=simbolo, orderId=order_id)
                    if ord_info.get("avgPrice") and float(ord_info["avgPrice"]) > 0:
                        precio_salida = float(ord_info["avgPrice"])
                except Exception as e:
                    print(f"⚠️ Error al consultar orden {order_id} por ID: {e}")

            # 2. Si sigue en 0, consultamos trades del par y filtramos para esta orden específica
            if precio_salida == 0 and order_id:
                try:
                    trades = self.client.get_account_trades(symbol=simbolo, limit=10)
                    cierre_trades = [t for t in trades if str(t.get("orderId")) == str(order_id)]
                    if cierre_trades:
                        precios = [float(t["price"]) for t in cierre_trades]
                        cantidades = [float(t["qty"]) for t in cierre_trades]
                        precio_salida = sum(p * q for p, q in zip(precios, cantidades)) / sum(cantidades)
                    else:
                        # Fallback por dirección para no cruzarse con la entrada
                        lado_correcto = (side == "BUY")
                        trades_filtrados = [t for t in trades if t.get("buyer") == lado_correcto]
                        if trades_filtrados:
                            precio_salida = float(trades_filtrados[-1]["price"])
                except Exception as e:
                    print(f"⚠️ Error consultando trades: {e}")

            # 3. Fallback final usando el ticker de mercado actual
            if precio_salida == 0:
                try:
                    precio_salida = float(self.client.ticker_price(symbol=simbolo)["price"])
                    print(f"⚠️ Usando precio de mercado como referencia: {precio_salida}")
                except:
                    pass

        except Exception as e:
            print(f"❌ Error cerrando posición: {e}")
            return 0.0

        pnl = 0.0
        if precio_salida > 0 and precio_entrada > 0:
            pnl = (precio_salida - precio_entrada) * cantidad * (1 if direccion == "LONG" else -1)
        print(f"✅ Posición cerrada @ {precio_salida} | P&L: {pnl:.2f} USD")
        return pnl
    
    def _obtener_smas(self, posicion: dict) -> tuple:
        """Obtiene SMA5 y SMA10 actuales desde Binance."""
        simbolo      = posicion["simbolo"]
        temporalidad = posicion.get("temporalidad", "12h")
        try:
            velas   = self.client.klines(symbol=simbolo, interval=temporalidad, limit=240)
            cierres = np.array([float(v[4]) for v in velas])
            sma5    = float(ti.sma(cierres, SMA_CORTA)[-1])
            sma10   = float(ti.sma(cierres, SMA_RAPIDA)[-1])
            return sma5, sma10
        except Exception as e:
            print(f"⚠️ Error calculando SMAs: {e}")
            return None, None

    def verificar_salida(self, posicion: dict) -> tuple:
        """
        Verifica si se debe cerrar la posición.
        Maneja dos fases:
          Fase 1: SL dinámico o TP 4%
          Fase 2 (tras cruzar SMA10): SL fijo o cruce SMA5

        Retorna: (motivo o None, posicion actualizada)
        """
        simbolo        = posicion["simbolo"]
        direccion      = posicion["direccion"]
        precio_entrada = posicion["precio_entrada"]
        sl_pct         = posicion.get("sl_pct", 0.02)
        tp_pct         = posicion.get("tp_pct", 0.04)
        fase           = posicion.get("fase", 1)

        try:
            precio_actual = float(self.client.ticker_price(symbol=simbolo)["price"])
        except:
            return None, posicion

        sma5_actual, sma10_actual = self._obtener_smas(posicion)
        if sma5_actual is None:
            return None, posicion

        cambio_pct = ((precio_actual - precio_entrada) / precio_entrada) * 100
        pnl_parcial = (cambio_pct / 100) * MONTO_USD * (1 if direccion == "LONG" else -1)
        color = "\033[91m" if pnl_parcial < 0 else "\033[92m"  # rojo o verde
        reset = "\033[0m"
        temporalidad = posicion.get("temporalidad", "")
        print(f"📊 {simbolo} ({temporalidad}) | Precio: {precio_actual:.4f} | Cambio: {cambio_pct:.2f}% | "
              f"P&L: {color}{pnl_parcial:.2f} USD{reset} | Fase: {fase} | SMA5: {sma5_actual:.4f} | SMA10: {sma10_actual:.4f}")

        if fase == 1:
            if direccion == "LONG":
                sl_precio = precio_entrada * (1 - sl_pct)
                tp_precio = precio_entrada * (1 + tp_pct)

                if precio_actual <= sl_precio:
                    return "SL", posicion
                if precio_actual >= tp_precio:
                    return "TP", posicion

                # Gatillo: precio cruza SMA10 hacia arriba → evaluar pasaje a fase 2
                if precio_actual >= sma10_actual:
                    diff = (sma5_actual - sma10_actual) / sma10_actual
                    
                    # Si el impulso es débil (corte menor al 1% o SMA5 por debajo de SMA10): cerrar de inmediato
                    if diff < 0.01:
                        return "SMA10_CLOSE", posicion
                        
                    # Si hay fuerza (corte del 1% o más): activar Fase 2 con Stop Loss seguro
                    p = min(SL_FASE2_MAX_PCT, diff)
                    sl_fase2 = sma10_actual * (1 - p)
                    posicion = {**posicion, "fase": 2, "sl_fase2": sl_fase2, "sma5_ref": sma5_actual}
                    print(f"🔀 Fase 2 activada | Nuevo SL: {sl_fase2:.4f} (colchón: {p*100:.2f}%)")

            elif direccion == "SHORT":
                sl_precio = precio_entrada * (1 + sl_pct)
                tp_precio = precio_entrada * (1 - tp_pct)

                if precio_actual >= sl_precio:
                    return "SL", posicion
                if precio_actual <= tp_precio:
                    return "TP", posicion

                # Gatillo: precio cruza SMA10 hacia abajo → evaluar pasaje a fase 2
                if precio_actual <= sma10_actual:
                    diff = (sma10_actual - sma5_actual) / sma10_actual
                    
                    # Si el impulso es débil (corte menor al 1% o SMA5 por sobre SMA10): cerrar de inmediato
                    if diff < 0.01:
                        return "SMA10_CLOSE", posicion
                        
                    # Si hay fuerza (corte del 1% o más): activar Fase 2 con Stop Loss seguro
                    p = min(SL_FASE2_MAX_PCT, diff)
                    sl_fase2 = sma10_actual * (1 + p)
                    posicion = {**posicion, "fase": 2, "sl_fase2": sl_fase2, "sma5_ref": sma5_actual}
                    print(f"🔀 Fase 2 activada | Nuevo SL: {sl_fase2:.4f} (colchón: {p*100:.2f}%)")

        elif fase == 2:
            sl_fase2 = posicion["sl_fase2"]

            if direccion == "LONG":
                if precio_actual <= sl_fase2:
                    return "SL_F2", posicion
                if precio_actual <= sma5_actual:
                    return "SMA5", posicion

            elif direccion == "SHORT":
                if precio_actual >= sl_fase2:
                    return "SL_F2", posicion
                if precio_actual >= sma5_actual:
                    return "SMA5", posicion

        return None, posicion