"""Decide si un run PROGRAMADO de GitHub debe saltarse porque ya hay datos frescos.

Contexto: los runs puntuales (04:52 y 11:52 hora de Guatemala) los dispara Cloudflare con
`workflow_dispatch`. El cron de GitHub queda solo como red de seguridad por si Cloudflare falla,
y GitHub lo retrasa 4-6 horas, así que suele caer 2-5 h después del run de las 11:52: en ese caso
se salta para no gastar llamadas de OilPriceAPI ni tokens del LLM.

Uso (en el workflow):  python scripts/frescura.py "<github.event_name>" >> "$GITHUB_OUTPUT"
Imprime SOLO una línea:  saltar=true | saltar=false
Cualquier duda o error = saltar=false (mejor un run de más que uno de menos).
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

CONSOLIDADO = Path(__file__).resolve().parent.parent / "data" / "export" / "consolidado.json"
HORAS_FRESCO = 6   # > retraso máximo del cron de GitHub tras el run de las 11:52 y < 7 h entre runs
# Horarios de los runs puntuales de Cloudflare (hora de Guatemala). El 8-dic GitHub retrasó
# su cron ~13 h y corrió a las 22:51 GT: la regla de 6 h no lo saltó y gastó cuota.
HORARIOS_GT = ((4, 52), (11, 52))
_GT = timezone(timedelta(hours=-6))


def edad_horas(ruta: Path = CONSOLIDADO, ahora: datetime | None = None) -> float | None:
    """Horas desde `actualizado_at` del consolidado; None si no se puede saber."""
    try:
        actualizado = datetime.fromisoformat(json.loads(Path(ruta).read_text(encoding="utf-8"))["actualizado_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if actualizado.tzinfo is None:
        return None
    ahora = ahora or datetime.now(timezone.utc)
    return (ahora - actualizado).total_seconds() / 3600


def ultimo_horario(ahora: datetime) -> datetime:
    """Último horario programado (HORARIOS_GT) que ya pasó, en hora de Guatemala."""
    local = ahora.astimezone(_GT)
    candidatos = [local.replace(hour=h, minute=m, second=0, microsecond=0) - timedelta(days=d)
                  for d in (0, 1) for h, m in HORARIOS_GT]
    return max(c for c in candidatos if c <= local)


def decidir(evento: str, ruta: Path = CONSOLIDADO, ahora: datetime | None = None, horas: float = HORAS_FRESCO) -> bool:
    """True = saltar el run. Solo el evento `schedule` puede saltarse; todo lo demás corre siempre.

    Se salta si el consolidado tiene menos de `horas` o si se generó DESPUÉS del último
    horario programado (ese run ya trajo los datos; uno más no aporta nada nuevo)."""
    if evento != "schedule":
        return False
    ahora = ahora or datetime.now(timezone.utc)
    edad = edad_horas(ruta, ahora)
    if edad is None or edad < 0:
        return False
    if edad < horas:
        return True
    return ahora - timedelta(hours=edad) >= ultimo_horario(ahora)


def main() -> int:
    evento = sys.argv[1] if len(sys.argv) > 1 else ""
    print(f"saltar={'true' if decidir(evento, CONSOLIDADO) else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
