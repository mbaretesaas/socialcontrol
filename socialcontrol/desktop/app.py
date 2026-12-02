"""Punto de entrada de la consola de granja de escritorio (PyQt6 + qasync)."""
import asyncio
import sys


def main() -> int:
    from PyQt6.QtWidgets import QApplication
    from qasync import QEventLoop

    from socialcontrol.farm.adb_client import ADBClient
    from socialcontrol.core.crypto import CryptoManager
    from socialcontrol.core.database import DatabaseManager
    from socialcontrol.core.env import env_flag, get_env
    from socialcontrol.desktop.main_window import MainWindow

    app = QApplication(sys.argv)

    # Bucle de eventos compartido entre PyQt6 y asyncio
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)

    db = DatabaseManager()  # data/socialcontrol.db por defecto (SC_DB_PATH para cambiarlo)
    crypto = CryptoManager()
    adb = ADBClient()

    # Agente remoto de la granja (panel web + API). SC_FARM_REMOTE_API=0 para desactivarlo.
    remote_server = None
    if env_flag("SC_FARM_REMOTE_API", default=True):
        try:
            from socialcontrol.farm.agent_api.server import RemoteServerThread, default_port
            remote_server = RemoteServerThread(port=int(get_env("SC_FARM_API_PORT") or default_port()))
            remote_server.start()
        except Exception as e:  # el control local debe funcionar aunque falle el remoto
            print(f"[farm-agent] no iniciado: {e}")

    window = MainWindow(db, crypto, adb, remote_server=remote_server)
    window.showMaximized()

    with loop:
        loop.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
