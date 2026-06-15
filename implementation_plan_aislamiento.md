# Plan de Implementación — Aislamiento de Posiciones y Compatibilidad Multi-Bot

Este plan detalla los cambios necesarios para evitar interferencias de otras posiciones abiertas en la cuenta de Binance (por otros bots o manualmente) y permitir que los bots de trading (R2 y Wyckoff) operen con total independencia ("como si las otras posiciones no existieran"), manteniendo el límite de una única posición activa abierta por cada bot.

## User Review Required

> [!IMPORTANT]
> - **Aislamiento de cantidad (R2 y Wyckoff):** Los bots ya no sincronizarán su cantidad registrada localmente hacia arriba si detectan que la posición en Binance es mayor (lo que ocurre si otro bot o trade manual se suma al mismo par). Solo sincronizarán hacia abajo en caso de cierres parciales.
> - **Cierre preciso:** Al cerrar una posición, cada bot mandará una orden para cerrar únicamente la cantidad que él mismo abrió/remanente, dejando intacta cualquier cantidad extra abierta por otros bots en el mismo par.
> - **Bypass de colisión (Wyckoff):** Se eliminará el bloqueo del bot Wyckoff que evitaba abrir una posición si ya existía una de Binance en el mismo token, permitiendo que abra su propia operación y la siga de forma independiente.

## Proposed Changes

### [Bot R2 - Cerebro]

#### [MODIFY] [R2_Google_Cerebro/main.py](file:///Users/efal/Proyectos/Python/tradeclaude/R2_Google_Cerebro/main.py) (Completado)
- Se implementó el aislamiento en el PASO 1.5 y se añadió `import json`.

---

### [Bot Wyckoff]

#### [MODIFY] [WYCKOFF/main.py](file:///Users/efal/Proyectos/Python/tradeclaude/WYCKOFF/main.py)
- Modificar el bloque de verificación y sincronización en el **PASO 2.1**:
  - Obtener el listado de posiciones mediante `client.get_position_risk()`.
  - Buscar la posición específica correspondiente al símbolo de `posicion_abierta` y la dirección esperada (soportando modo One-way y Hedge).
  - Si la cantidad real en Binance es menor que la cantidad registrada localmente (`cantidad_restante`), sincronizar la cantidad registrada hacia abajo.
  - Si es mayor, mantener la cantidad local original.
  - Si la posición no existe o tiene dirección opuesta, limpiar el estado local y remover el archivo `estado_posicion_wyckoff.json`.
- Modificar el **PASO 5** para eliminar la verificación de colisión (líneas 217-228), permitiendo abrir la posición de forma independiente aunque otro bot tenga una activa en el mismo par.

## Verification Plan

### Manual Verification
1. Ejecutar chequeo de compilación en `WYCKOFF/main.py`.
2. Simular el comportamiento del Wyckoff bot mediante pruebas de lógica para asegurar que el aislamiento de cantidad y la eliminación de colisiones operan correctamente.
