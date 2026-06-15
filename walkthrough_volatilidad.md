# Walkthrough: Wyckoff, Multitarea & Filtros de Volatilidad R2

Hemos completado exitosamente todas las fases de desarrollo y su estabilización operativa:
1. La creación del **Bot de Trading Wyckoff** en `/Users/efal/Proyectos/Python/tradeclaude/WYCKOFF` (estabilizado con Stop Loss local).
2. La habilitación de **Multitarea (hasta 2 posiciones simultáneas)** en `R2_Google_Cerebro`.
3. La incorporación de un **Filtro de Volatilidad de doble capa** en `R2_Google_Cerebro`.

---

## Fase 1: Bot de Trading Wyckoff (Estabilización SL/TP Local)

### El Desafío de la API de Binance (Error -4120)
Al intentar colocar órdenes de tipo `STOP_MARKET` de forma nativa a través del endpoint estándar de futuros, la API de Binance puede devolver la excepción:
`❌ (400, -4120, 'Order type not supported for this endpoint. Please use the Algo Order API endpoints instead.')`

Para eliminar esta excepción de raíz y garantizar una ejecución estable:
* **[orden.py (WYCKOFF)](file:///Users/efal/Proyectos/Python/tradeclaude/WYCKOFF/orden.py)**: Modificamos el bot para que **no intente colocar órdenes físicas de Stop Loss en Binance**. El Stop Loss inicial, la toma parcial (TP1 al 50%) y el ajuste de SL a Break-Even (precio de entrada) se monitorean y ejecutan **localmente por software** mediante el loop del bot, lo cual es idéntico a la robusta lógica que usa R2.
* **[main.py (WYCKOFF)](file:///Users/efal/Proyectos/Python/tradeclaude/WYCKOFF/main.py)**: Simplificamos el bloque de verificación del ciclo para reaccionar al Stop Loss local (`SL_LOCAL`) y realizar cierres y notificaciones automáticas inmediatas a mercado.

---

## Fase 2: Multitarea en R2_Google_Cerebro
*Para detalles sobre la lógica de gestión de 2 posiciones simultáneas y sincronización dinámica, consulta la Fase 2 en la versión anterior.*

---

## Fase 3: Filtro de Volatilidad en R2_Google_Cerebro
*Para detalles sobre el descarte automático de activos altamente volátiles por cambio de 24h y ATR diario, consulta la Fase 3 en la versión anterior.*

---

## Resolución de Bug: Bucle Infinito (Spin-Lock) en Cooldown

### Causa
Tanto en `WYCKOFF/main.py` como en `R2_Google_Cerebro/main.py`, la lógica calculaba el tiempo restante para habilitar el escáner redondeándolo como entero: `espera = int(ESPERA_ENTRE_OPS - tiempo_desde_ultima)`.
Cuando este valor era inferior a `1.0` segundo, el redondeo lo convertía en `0`.
- En el caso de `WYCKOFF/main.py`, al ejecutarse `time.sleep(min(espera, 30))` con `espera = 0`, el script dormía 0 segundos y luego continuaba con la instrucción `continue`, provocando un bucle infinito que saturaba la CPU e imprimía repetidamente `⏳ Esperando 0s para habilitar el escáner...`.

### Solución Aplicada
1. **[WYCKOFF/main.py](file:///Users/efal/Proyectos/Python/tradeclaude/WYCKOFF/main.py)**: Se añadió una validación condicional `if espera > 0:` antes de dormir y reiniciar la iteración con `continue`. Si `espera <= 0`, el bot procede inmediatamente al siguiente paso (escaneo de mercado).
2. **[R2_Google_Cerebro/main.py](file:///Users/efal/Proyectos/Python/tradeclaude/R2_Google_Cerebro/main.py)**: Se aplicó un cambio similar en el cooldown para habilitar inmediatamente el escaneo (`debe_escanear = True`) si el tiempo restante redondeado es 0 o menor, en vez de imprimir un mensaje confuso de espera de 0 segundos.
