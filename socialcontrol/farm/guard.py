"""Guardia de cumplimiento para comandos ``adb shell``.

La granja solo opera cuentas oficiales de clientes y de forma asistida por un
operador. ``ShellGuard`` bloquea los comandos que permitirían evasión de
detección o manipulación de identidad/red del dispositivo:

- proxies globales (``http_proxy``), rotación de IP (modo avión, ``svc data``/``svc wifi``),
- suplantación de ``android_id`` o propiedades del sistema (``setprop``),
- ubicación simulada (``mock_location``), ``iptables``,
- comandos ``input`` (toques/texto) salvo que los origine un operador explícito.

Ver ``docs/COMPLIANCE.md``.
"""
from __future__ import annotations

import re
from typing import Iterable, Pattern


class ForbiddenCommandError(PermissionError):
    """El comando solicitado viola la política de cumplimiento de la granja."""


_FORBIDDEN: tuple[tuple[str, Pattern[str]], ...] = tuple(
    (reason, re.compile(pattern, re.IGNORECASE))
    for reason, pattern in (
        ("proxy global", r"settings\s+put\s+global\s+(global_)?http_proxy"),
        ("proxy global", r"settings\s+put\s+global\s+global_http_proxy_(host|port)"),
        ("suplantación de android_id", r"settings\s+put\s+secure\s+android_id"),
        ("ubicación simulada", r"appops\b.*\bmock_location"),
        ("ubicación simulada", r"android:mock_location"),
        ("modificación de propiedades del sistema", r"(^|[\s;&|])setprop\b"),
        ("rotación de red", r"(^|[\s;&|])svc\s+(data|wifi)\s+(enable|disable)\b"),
        ("modo avión", r"cmd\s+connectivity\s+airplane-mode"),
        ("modo avión", r"settings\s+put\s+global\s+airplane_mode_on"),
        ("modo avión", r"am\s+broadcast\b.*AIRPLANE_MODE"),
        ("manipulación de red", r"(^|[\s;&|])(ip6?tables)\b"),
    )
)

_INPUT = re.compile(r"(^|[\s;&|])input\s+\w+", re.IGNORECASE)


class ShellGuard:
    """Valida comandos de shell antes de enviarlos al dispositivo."""

    @staticmethod
    def check(cmd: str, operator: bool = False) -> None:
        """Lanza ``ForbiddenCommandError`` si ``cmd`` está prohibido.

        ``operator=True`` indica que la acción la origina un humano desde la
        consola (por ejemplo un toque en el control remoto); solo así se
        permiten los comandos ``input``.
        """
        text = " ".join((cmd or "").split())
        for reason, pattern in _FORBIDDEN:
            if pattern.search(text):
                raise ForbiddenCommandError(f"Comando prohibido ({reason}): {cmd!r}")
        if not operator and _INPUT.search(text):
            raise ForbiddenCommandError(
                f"Los comandos 'input' requieren un operador explícito: {cmd!r}"
            )

    @classmethod
    def check_args(cls, args: Iterable[str], operator: bool = False) -> None:
        """Igual que ``check`` pero para argumentos ya separados."""
        cls.check(" ".join(str(a) for a in args), operator=operator)

    @staticmethod
    def is_allowed(cmd: str, operator: bool = False) -> bool:
        try:
            ShellGuard.check(cmd, operator=operator)
            return True
        except ForbiddenCommandError:
            return False
