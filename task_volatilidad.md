# Lista de Tareas: Bot de Trading Wyckoff, Multitarea & Filtro R2

## Fase 1: Bot de Trading Wyckoff
- [x] Crear la estructura del proyecto en `/Users/efal/Proyectos/Python/tradeclaude/WYCKOFF`
- [x] Configurar `x_claves.py` local para importar las credenciales del directorio padre
- [x] Crear `config.py` con parámetros específicos de Wyckoff y temporalidades (1d, 4h, 15m)
- [x] Crear `logger.py` para el registro local de transacciones
- [x] Crear `telegram_bot.py` para notificaciones operativas
- [x] Crear `contexto.py` para extracción de klines multi-timeframe y volumen relativo (V20)
- [x] Crear `cerebro.py` con el Prompt del Método Wyckoff y parser de decisión JSON
- [x] Crear `scanner.py` con filtro de volumen mínimo y extremos del rango (soportes/resistencias)
- [x] Crear `orden.py` para la ejecución de órdenes limit/market con SL y TP basados en Wyckoff y R/R 1:3
- [x] Crear `main.py` con el loop principal, soporte paralelo e independencia de posiciones
- [x] Crear script de prueba `test_wyckoff_cerebro.py` para validar la integración con Claude
- [x] Validar funcionamiento en TESTNET y documentar en `walkthrough.md`

## Fase 2: Multitarea en R2_Google_Cerebro
- [x] Modificar `main.py` de `R2_Google_Cerebro` para soportar una lista `posiciones_abiertas` (máx 2)
- [x] Implementar la sincronización/reconstrucción de múltiples posiciones al inicio del ciclo
- [x] Actualizar el monitoreo de posiciones concurrentes e invalidación en `main.py`
- [x] Adaptar la lógica de escaneo para que opere si hay menos de 2 posiciones y evite duplicar símbolos
- [x] Validar que `R2_Google_Cerebro` arranca correctamente sin excepciones en TESTNET

## Fase 3: Filtro de Volatilidad en R2_Google_Cerebro
- [x] Modificar `config.py` de `R2_Google_Cerebro` para añadir las constantes `VOLATILIDAD_MAX_24H` y `ATR_DIARIO_MAX_PCT`
- [x] Modificar `scanner.py` de `R2_Google_Cerebro` para importar las constantes y añadir filtrado de 24h
- [x] Implementar el método `_validar_volatilidad_atr(simbolo)` en `scanner.py`
- [x] Integrar la validación de ATR en el ciclo del escáner en `scanner.py`
- [x] Validar en TESTNET que el bot arranca y filtra correctamente por volatilidad
