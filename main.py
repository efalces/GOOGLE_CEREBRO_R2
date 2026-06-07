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

    posiciones_abiertas = []
    ultima_operacion_t  = 0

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

            # --- PASO 1.5: Verificar y sincronizar posiciones reales en Binance ---
            try:
                posiciones_risk = client.get_position_risk()
                posiciones_reales_binance = [p for p in posiciones_risk if float(p["positionAmt"]) != 0]

                # A. Limpiar posiciones locales que ya no existen en Binance (fueron cerradas por SL/TP o manualmente)
                simbolos_reales_set = {p["symbol"] for p in posiciones_reales_binance}
                posiciones_abiertas_filtradas = []
                for pos in posiciones_abiertas:
                    if pos["simbolo"] in simbolos_reales_set:
                        posiciones_abiertas_filtradas.append(pos)
                    else:
                        print(f"⚠️ Posición de {pos['simbolo']} ya no existe en Binance. Limpiando estado local.")
                posiciones_abiertas = posiciones_abiertas_filtradas

                # B. Reconstruir posiciones de Binance que no estén registradas localmente
                for pos_bin in posiciones_reales_binance:
                    simbolo_real = pos_bin["symbol"]
                    if not any(pos["simbolo"] == simbolo_real for pos in posiciones_abiertas):
                        amt = float(pos_bin["positionAmt"])
                        direccion_real = "LONG" if amt > 0 else "SHORT"
                        precio_entrada_real = float(pos_bin["entryPrice"])
                        print(f"⚠️ Posición detectada en Binance sin estado local: "
                              f"{direccion_real} {simbolo_real} @ {precio_entrada_real}. Reconstruyendo...")
                        nueva_pos = {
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
                        posiciones_abiertas.append(nueva_pos)
                        print(f"🔧 Estado reconstruido para {simbolo_real}. Se retoma monitoreo.")
                        time.sleep(2)
            except Exception as e:
                print(f"⚠️ Error verificando posiciones en Binance: {e}")

            # --- PASO 2: Monitorear posiciones abiertas con dos fases ---
            if posiciones_abiertas:
                posiciones_a_mantener = []
                hubo_cierre = False
                
                for pos in posiciones_abiertas:
                    motivo, pos_actualizada = orden.verificar_salida(pos)

                    if motivo in ("SL", "TP", "SL_F2", "SMA5", "SMA10_RECHAZO", "SMA10_CLOSE"):
                        emojis = {
                            "SL":           "🔴 Stop Loss",
                            "TP":           "🟢 Take Profit",
                            "SL_F2":        "🟠 Stop Loss Fase 2",
                            "SMA5":         "🟢 Cruce SMA5",
                            "SMA10_RECHAZO":"🟡 SMA5 no acompañó cruce SMA10",
                            "SMA10_CLOSE":  "🟢 Cierre en SMA10 (impulso débil)",
                        }
                        print(f"{emojis.get(motivo, motivo)} tocado en {pos_actualizada['simbolo']}. Cerrando...")
                        pnl = orden.cerrar(pos_actualizada)
                        logger.registrar({
                            "simbolo":       pos_actualizada["simbolo"],
                            "direccion":     pos_actualizada["direccion"],
                            "temporalidad":  pos_actualizada.get("temporalidad", ""),
                            "entrada":       pos_actualizada["precio_entrada"],
                            "motivo_salida": motivo,
                            "fase_salida":   pos_actualizada.get("fase", 1),
                            "pnl":           pnl
                        })

                        try:
                            enviar_mensaje(
                                f"{emojis.get(motivo, motivo)} CIERRE {pos_actualizada['direccion']} {pos_actualizada['simbolo']}\n"
                                f"Motivo: {motivo}\n"
                                f"P&L: {pnl:.2f} USD\n"
                                f"P&L acumulado: {logger.pnl_acumulado():.2f} USD"
                            )
                        except Exception as e:
                            print(f"❌ Error al enviar mensaje de cierre a Telegram: {e}")

                        hubo_cierre = True
                        ultima_operacion_t = time.time()
                    else:
                        fase = pos_actualizada.get("fase", 1)
                        print(f"⏳ Posición abierta {pos_actualizada['simbolo']} (Fase {fase}). Monitoreando...")
                        posiciones_a_mantener.append(pos_actualizada)
                
                posiciones_abiertas = posiciones_a_mantener
                
                # Si tenemos el límite lleno de 2 posiciones y no cerramos ninguna, dormimos y pasamos al siguiente ciclo
                if len(posiciones_abiertas) >= 2 and not hubo_cierre:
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
            señal = None
            if len(posiciones_abiertas) < 2:
                señal = scanner.buscar_oportunidad()
            else:
                print("⏸️  Límite de 2 posiciones alcanzado. Saltando escaneo.")

            # --- PASO 5: Consultar a Claude y ejecutar ---
            if señal:
                simbolo_señal = señal["simbolo"]
                print(f"🎯 Señal R2: {señal['direccion']} en {simbolo_señal} ({señal['temporalidad']})")
                
                # Evitar abrir dos posiciones en el mismo símbolo
                if any(pos["simbolo"] == simbolo_señal for pos in posiciones_abiertas):
                    print(f"⏸️  Ya hay una posición abierta en {simbolo_señal}. Saltando señal duplicada.")
                else:
                    # Obtener contexto de derivados del activo para Claude
                    datos_contexto = proveedor_contexto.obtener_contexto_mercado(simbolo_señal)
                    
                    if cerebro.confirmar(señal, datos_contexto):
                        print(
                            f"📏 SMA10 1h al entrar: [-2]={señal.get('sma10_1h_2', 0):.6f} | [-3]={señal.get('sma10_1h_3', 0):.6f} | [-4]={señal.get('sma10_1h_4', 0):.6f}")
                        print(f"🚀 Claude confirmó. Abriendo posición...")
                        nueva_pos = orden.abrir(simbolo_señal, señal["direccion"])
                        if nueva_pos:
                            # Agregar datos de la señal a la posición
                            nueva_pos = {
                                **nueva_pos,
                                "temporalidad": señal["temporalidad"],
                                "sl_pct":       min(SL_MAX_PCT, señal.get("distancia", SL_MAX_PCT)),
                                "tp_pct":       0.04,
                            }
                            posiciones_abiertas.append(nueva_pos)

                            try:
                                enviar_mensaje(
                                    f"🚀 APERTURA {señal['direccion']} {simbolo_señal} ({señal['temporalidad']})\n"
                                    f"Precio: {señal['precio']:.6f}\n"
                                    f"RSI2: {señal['rsi2']:.1f}\n"
                                    f"SL: {nueva_pos['sl_pct'] * 100:.1f}%"
                                )
                            except Exception as e:
                                print(f"❌ Error al enviar mensaje de cierre a Telegram: {e}")
                        else:
                            print("❌ No se pudo abrir la orden.")
                    else:
                        print("⏸️  Claude rechazó la señal.")
            else:
                if len(posiciones_abiertas) < 2:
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