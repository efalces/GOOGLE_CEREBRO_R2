# ============================================================
# main.py — Loop principal del bot. Esto es lo que ejecutás.
# ============================================================
import subprocess
import os
import json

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


STATE_FILE = "posicion_estado.json"

def guardar_estado(posicion):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(posicion, f, indent=2)
        print(f"💾 Estado local guardado para {posicion['simbolo']}.")
    except Exception as e:
        print(f"⚠️ Error al guardar estado local: {e}")

def cargar_estado():
    if not os.path.exists(STATE_FILE):
        return None
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Error al cargar estado local: {e}")
        return None

def limpiar_estado():
    if os.path.exists(STATE_FILE):
        try:
            os.remove(STATE_FILE)
            print("🧹 Estado local limpiado.")
        except Exception as e:
            print(f"⚠️ Error al eliminar estado local: {e}")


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

    # Cargar estado guardado al iniciar (para sobrevivir a reinicios)
    posicion_abierta = cargar_estado()
    if posicion_abierta and posicion_abierta.get("sl_pct", 0) > SL_MAX_PCT:
        print(f"⚠️ El SL_MAX_PCT en config.py ({SL_MAX_PCT}) es menor que el registrado localmente ({posicion_abierta['sl_pct']}). Ajustando SL de la operación a {SL_MAX_PCT}.")
        posicion_abierta["sl_pct"] = SL_MAX_PCT
        guardar_estado(posicion_abierta)
    ultima_operacion_t = 0
    ultimo_escaneo_t    = 0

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

            # --- PASO 1.5: Verificar y sincronizar posición real en Binance ---
            if posicion_abierta:
                try:
                    posiciones_risk = client.get_position_risk()
                    # Buscamos si la posición que abrimos nosotros sigue activa en Binance
                    # Soportamos tanto modo One-way (positionSide="BOTH") como modo Hedge (positionSide="LONG"/"SHORT")
                    lado_esperado = "LONG" if posicion_abierta["direccion"] == "LONG" else "SHORT"
                    pos_bin = next((
                        p for p in posiciones_risk 
                        if p["symbol"] == posicion_abierta["simbolo"] 
                        and p["positionSide"] in ("BOTH", lado_esperado)
                    ), None)
                    
                    amt = float(pos_bin["positionAmt"]) if pos_bin else 0.0
                    direccion_correcta = (posicion_abierta["direccion"] == "LONG" and amt > 0) or \
                                         (posicion_abierta["direccion"] == "SHORT" and amt < 0)
                    
                    if pos_bin and direccion_correcta:
                        amt_real = abs(amt)
                        # Sincronizamos solo a la baja para no adoptar cantidades de otros bots o trades manuales
                        if amt_real < posicion_abierta["cantidad"]:
                            print(f"⚠️ La cantidad real en Binance ({amt_real}) es menor que la registrada ({posicion_abierta['cantidad']}). Sincronizando a la baja.")
                            posicion_abierta["cantidad"] = amt_real
                            guardar_estado(posicion_abierta)
                        elif amt_real > posicion_abierta["cantidad"]:
                            print(f"ℹ️ Cantidad en Binance ({amt_real}) es mayor que la registrada ({posicion_abierta['cantidad']}). Ignorando excedente (posible otro bot).")
                    else:
                        # Ya no está activa en Binance en la dirección correcta (cerrada por SL/TP, manualmente o por otro bot)
                        print(f"⚠️ La posición de {posicion_abierta['simbolo']} ya no existe o cambió de dirección en Binance. Limpiando estado local.")
                        posicion_abierta = None
                        limpiar_estado()
                except Exception as e:
                    print(f"⚠️ Error verificando posiciones en Binance: {e}")

            # --- PASO 2: Monitorear posición abierta con dos fases ---
            if posicion_abierta:
                motivo, pos_actualizada = orden.verificar_salida(posicion_abierta)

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

                    posicion_abierta = None
                    limpiar_estado()
                    ultima_operacion_t = time.time()
                else:
                    posicion_abierta = pos_actualizada
                    guardar_estado(posicion_abierta)
                    fase = posicion_abierta.get("fase", 1)
                    print(f"⏳ Posición abierta {posicion_abierta['simbolo']} (Fase {fase}). Monitoreando...")

            # --- PASO 4: Escanear mercado si corresponde ---
            señal = None
            debe_escanear = False
            
            if posicion_abierta:
                # No escaneamos si ya tenemos una posición activa
                pass
            else:
                tiempo_desde_ultimo_escaneo = time.time() - ultimo_escaneo_t
                tiempo_desde_ultima_op = time.time() - ultima_operacion_t
                
                if tiempo_desde_ultimo_escaneo >= ESPERA_ENTRE_ESCANEOS:
                    if tiempo_desde_ultima_op >= ESPERA_ENTRE_OPS:
                        debe_escanear = True
                    else:
                        espera_restante = int(ESPERA_ENTRE_OPS - tiempo_desde_ultima_op)
                        if espera_restante > 0:
                            print(f"⏳ Cooldown activo. Esperando {espera_restante}s para volver a escanear...")
                        else:
                            debe_escanear = True
                else:
                    segundos_restantes = int(ESPERA_ENTRE_ESCANEOS - tiempo_desde_ultimo_escaneo)
                    print(f"📡 Próximo escaneo programado en {segundos_restantes}s...")
            
            if debe_escanear:
                print(f"\n--- PASO 4: Escanear mercado ---")
                ultimo_escaneo_t = time.time()
                señal = scanner.buscar_oportunidad()
                if not señal:
                    print("⏸️  Sin señal R2.")

            # --- PASO 5: Consultar a Claude y ejecutar ---
            if señal:
                simbolo_señal = señal["simbolo"]
                print(f"🎯 Señal R2: {señal['direccion']} en {simbolo_señal} ({señal['temporalidad']})")
                
                # Obtener contexto de derivados del activo para Claude
                datos_contexto = proveedor_contexto.obtener_contexto_mercado(simbolo_señal)
                
                if cerebro.confirmar(señal, datos_contexto):
                    print(
                        f"📏 SMA10 1h al entrar: [-2]={señal.get('sma10_1h_2', 0):.6f} | [-3]={señal.get('sma10_1h_3', 0):.6f} | [-4]={señal.get('sma10_1h_4', 0):.6f}")
                    print(f"🚀 Claude confirmó. Abriendo posición...")
                    nueva_pos = orden.abrir(simbolo_señal, señal["direccion"])
                    if nueva_pos:
                        # Agregar datos de la señal a la posición
                        posicion_abierta = {
                            **nueva_pos,
                            "temporalidad": señal["temporalidad"],
                            "sl_pct":       min(SL_MAX_PCT, señal.get("distancia", SL_MAX_PCT)),
                            "tp_pct":       0.04,
                        }
                        guardar_estado(posicion_abierta)

                        try:
                            enviar_mensaje(
                                f"🚀 APERTURA {señal['direccion']} {simbolo_señal} ({señal['temporalidad']})\n"
                                f"Precio: {señal['precio']:.6f}\n"
                                f"RSI2: {señal['rsi2']:.1f}\n"
                                f"SL: {posicion_abierta['sl_pct'] * 100:.1f}%"
                            )
                        except Exception as e:
                            print(f"❌ Error al enviar mensaje de apertura a Telegram: {e}")
                        
                        ultima_operacion_t = time.time()
                        time.sleep(5)
                    else:
                        print("❌ No se pudo abrir la orden.")
                else:
                    print("⏸️  Claude rechazó la señal.")

            # Dormimos 30 segundos en cada iteración del ciclo para un monitoreo constante
            time.sleep(30)

        except Exception as ce:
            print(f"\n❌ ERROR INESPERADO EN EL CICLO PRINCIPAL: {ce}")
            try:
                enviar_mensaje(f"⚠️ El bot detectó un error inesperado en el ciclo principal: {ce}\nReintentando en 30 segundos...")
            except Exception as te:
                print(f"❌ No se pudo enviar alerta a Telegram: {te}")
            time.sleep(30)


if __name__ == "__main__":
    main()