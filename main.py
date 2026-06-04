# ============================================================
# main.py — Loop principal del bot. Esto es lo que ejecutás.
# ============================================================
import subprocess
import os

if "caffeinate" not in os.environ.get("_", ""):
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])

import time
from datetime import datetime
from binance.um_futures import UMFutures
from telegram_bot import enviar_mensaje


from config import (
    BINANCE_API_KEY, BINANCE_API_SECRET,
    TESTNET, PERDIDA_MAX_USD, GANANCIA_MAX_USD, ESPERA_ENTRE_OPS, ESPERA_ENTRE_ESCANEOS,
    SL_MAX_PCT
)
from scanner import Scanner
from cerebro import Cerebro
from orden   import Orden
from logger  import Logger
from contexto import ProveedorContexto


def main():
    print("=" * 50)
    print("🤖 BOT DE TRADING INICIANDO")
    print(f"   Modo: {'TESTNET (dinero ficticio)' if TESTNET else '⚠️  REAL'}")
    print(f"   Pérdida máxima: ${PERDIDA_MAX_USD}")
    print(f"   Ganancia máxima: ${GANANCIA_MAX_USD}")
    print("=" * 50)

    if TESTNET:
        client = UMFutures(
            key=BINANCE_API_KEY,
            secret=BINANCE_API_SECRET,
            base_url="https://testnet.binancefuture.com"
        )
    else:
        client = UMFutures(key=BINANCE_API_KEY, secret=BINANCE_API_SECRET)

    cerebro = Cerebro()
    scanner = Scanner(client, cerebro)
    orden = Orden(client)
    logger = Logger()
    proveedor_contexto = ProveedorContexto(client)

    posicion_abierta   = None
    ultima_operacion_t = 0

    while True:
        try:
            ahora = datetime.now().strftime("%H:%M:%S")
            print(f"\n{'='*50}")
            print(f"🕐 Ciclo: {ahora}")

            # --- PASO 1: Verificar límites de P&L ---
            pnl_total = logger.pnl_acumulado()
            color = "\033[91m" if pnl_total < 0 else "\033[92m"
            reset = "\033[0m"
            print(f"💰 P&L acumulado: {color}${pnl_total:.2f}{reset}")

            if pnl_total <= -PERDIDA_MAX_USD:
                print(f"🛑 Pérdida máxima alcanzada (${pnl_total:.2f}). Bot apagado.")
                break

            if pnl_total >= GANANCIA_MAX_USD:
                print(f"🎯 Ganancia máxima alcanzada (${pnl_total:.2f}). Bot apagado.")
                break

            # --- PASO 1.5: Verificar posiciones reales en Binance ---
            try:
                posiciones = client.get_position_risk()
                posiciones_reales = [p for p in posiciones if float(p["positionAmt"]) != 0]
                hay_posicion_real = len(posiciones_reales) > 0

                if hay_posicion_real and not posicion_abierta:
                    pos = posiciones_reales[0]
                    simbolo_real = pos["symbol"]
                    amt = float(pos["positionAmt"])
                    precio_entrada_real = float(pos["entryPrice"])
                    direccion_real = "LONG" if amt > 0 else "SHORT"
                    print(f"⚠️ Posición detectada en Binance sin estado local: "
                          f"{direccion_real} {simbolo_real} @ {precio_entrada_real}. Reconstruyendo...")
                    posicion_abierta = {
                        "simbolo":        simbolo_real,
                        "direccion":      direccion_real,
                        "cantidad":       abs(amt),
                        "precio_entrada": precio_entrada_real,
                        "timestamp":      time.time(),
                        "fase":           1,
                        "sl_pct":         SL_MAX_PCT,
                        "tp_pct":         0.04,
                        "sl_fase2":       None,
                        "sma5_ref":       None,
                        "temporalidad":   "12h",  # fallback conservador
                    }
                    print(f"🔧 Estado reconstruido para {simbolo_real}. Se retoma monitoreo.")
                    time.sleep(5)
                    continue

                if not hay_posicion_real and posicion_abierta:
                    print(f"⚠️ No hay posición real en Binance pero hay estado local de "
                          f"{posicion_abierta['simbolo']}. Limpiando estado...")
                    posicion_abierta = None
            except Exception as e:
                print(f"⚠️ Error verificando posiciones en Binance: {e}")

            # --- PASO 2: Monitorear posición abierta con dos fases ---
            if posicion_abierta:
                motivo, posicion_abierta = orden.verificar_salida(posicion_abierta)

                if motivo in ("SL", "TP", "SL_F2", "SMA5", "SMA10_RECHAZO", "SMA10_CLOSE"):
                    emojis = {
                        "SL":           "🔴 Stop Loss",
                        "TP":           "🟢 Take Profit",
                        "SL_F2":        "🟠 Stop Loss Fase 2",
                        "SMA5":         "🟢 Cruce SMA5",
                        "SMA10_RECHAZO":"🟡 SMA5 no acompañó cruce SMA10",
                        "SMA10_CLOSE":  "🟢 Cierre en SMA10 (impulso débil)",
                    }
                    print(f"{emojis.get(motivo, motivo)} tocado. Cerrando...")
                    pnl = orden.cerrar(posicion_abierta)
                    logger.registrar({
                        "simbolo":       posicion_abierta["simbolo"],
                        "direccion":     posicion_abierta["direccion"],
                        "temporalidad":  posicion_abierta.get("temporalidad", ""),
                        "entrada":       posicion_abierta["precio_entrada"],
                        "motivo_salida": motivo,
                        "fase_salida":   posicion_abierta.get("fase", 1),
                        "pnl":           pnl
                    })

                    try:
                        enviar_mensaje(
                            f"{emojis.get(motivo, motivo)} CIERRE {posicion_abierta['direccion']} {posicion_abierta['simbolo']}\n"
                            f"Motivo: {motivo}\n"
                            f"P&L: {pnl:.2f} USD\n"
                            f"P&L acumulado: {logger.pnl_acumulado():.2f} USD"
                        )
                    except Exception as e:
                        print(f"❌ Error al enviar mensaje de cierre a Telegram: {e}")

                    posicion_abierta   = None
                    ultima_operacion_t = time.time()

                else:
                    fase = posicion_abierta.get("fase", 1)
                    print(f"⏳ Posición abierta (Fase {fase}). Monitoreando...")
                    time.sleep(30)
                    continue

            # --- PASO 3: Verificar tiempo mínimo entre operaciones ---
            tiempo_desde_ultima = time.time() - ultima_operacion_t
            if tiempo_desde_ultima < ESPERA_ENTRE_OPS:
                espera = int(ESPERA_ENTRE_OPS - tiempo_desde_ultima)
                print(f"⏳ Esperando {espera}s para la próxima operación...")
                time.sleep(min(espera, 60))
                continue

            # --- PASO 4: Escanear mercado ---
            señal = scanner.buscar_oportunidad()

            # --- PASO 5: Consultar a Claude y ejecutar ---
            if señal:
                print(f"🎯 Señal R2: {señal['direccion']} en {señal['simbolo']} ({señal['temporalidad']})")
                
                # Obtener contexto de derivados del activo para Claude
                datos_contexto = proveedor_contexto.obtener_contexto_mercado(señal["simbolo"])
                
                if cerebro.confirmar(señal, datos_contexto):
                    print(
                        f"📏 SMA10 1h al entrar: [-2]={señal.get('sma10_1h_2', 0):.6f} | [-3]={señal.get('sma10_1h_3', 0):.6f} | [-4]={señal.get('sma10_1h_4', 0):.6f}")
                    print(f"🚀 Claude confirmó. Abriendo posición...")
                    posicion_abierta = orden.abrir(señal["simbolo"], señal["direccion"])
                    if posicion_abierta:
                        # Agregar datos de la señal a la posición
                        posicion_abierta = {
                            **posicion_abierta,
                            "temporalidad": señal["temporalidad"],
                            "sl_pct":       min(SL_MAX_PCT, señal.get("distancia", SL_MAX_PCT)),
                            "tp_pct":       0.04,
                        }

                        try:
                            enviar_mensaje(
                                f"🚀 APERTURA {señal['direccion']} {señal['simbolo']} ({señal['temporalidad']})\n"
                                f"Precio: {señal['precio']:.6f}\n"
                                f"RSI2: {señal['rsi2']:.1f}\n"
                                f"SL: {posicion_abierta['sl_pct'] * 100:.1f}%"
                            )
                        except Exception as e:
                            print(f"❌ Error al enviar mensaje de cierre a Telegram: {e}")

                    else:
                        print("❌ No se pudo abrir la orden.")
                else:
                    print("⏸️  Claude rechazó la señal.")
            else:
                print("⏸️  Sin señal R2.")

            time.sleep(ESPERA_ENTRE_ESCANEOS)

        except Exception as ce:
            print(f"\n❌ ERROR INESPERADO EN EL CICLO PRINCIPAL: {ce}")
            try:
                enviar_mensaje(f"⚠️ El bot detectó un error inesperado en el ciclo principal: {ce}\nReintentando en 30 segundos...")
            except Exception as te:
                print(f"❌ No se pudo enviar alerta a Telegram: {te}")
            time.sleep(30)


if __name__ == "__main__":
    main()