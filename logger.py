# ============================================================
# logger.py — Registra cada operación en operaciones_r2.json
# ============================================================

import json
import os
from datetime import datetime

LOG_FILE = "operaciones_r2.json"


class Logger:
    def __init__(self):
        if not os.path.exists(LOG_FILE):
            self._guardar([])

    def registrar(self, operacion: dict):
        operacion["fecha"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        historial = self.cargar()
        historial.append(operacion)
        self._guardar(historial)
        print(f"📝 Operación registrada: {operacion}")

    def cargar(self) -> list:
        try:
            with open(LOG_FILE, "r") as f:
                return json.load(f)
        except:
            return []

    def pnl_acumulado(self) -> float:
        return sum(op.get("pnl", 0) for op in self.cargar())

    def _guardar(self, historial: list):
        with open(LOG_FILE, "w") as f:
            json.dump(historial, f, indent=2, ensure_ascii=False)