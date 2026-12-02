import asyncio
import os
import re
import shutil
from typing import List, Optional, Tuple

from socialcontrol.farm.device_queue import DeviceQueueManager
from socialcontrol.farm.guard import ShellGuard
from socialcontrol.core.paths import project_root, user_home

# Carpeta antigua del scrcpy empaquetado (compatibilidad).
LEGACY_SCRCPY_DIR = "scrcpy-win64-v4.0"


def resolve_adb_path(root: Optional[str] = None) -> str:
    """Resuelve el ejecutable de ADB.

    Orden: ``SC_ADB_PATH`` → ``vendor/scrcpy/adb.exe`` → carpeta antigua
    empaquetada → ``adb`` del PATH.
    """
    override = os.getenv("SC_ADB_PATH")
    if override and os.path.exists(override):
        return override
    root = root or str(project_root())
    exe = "adb.exe" if os.name == "nt" else "adb"
    for candidate in (
        os.path.join(root, "vendor", "scrcpy", exe),
        os.path.join(root, LEGACY_SCRCPY_DIR, exe),
    ):
        if os.path.exists(candidate):
            return candidate
    return shutil.which("adb") or "adb"


def resolve_scrcpy_path(configured: Optional[str] = None, root: Optional[str] = None) -> str:
    """Resuelve el ejecutable de scrcpy (``vendor/scrcpy`` → carpeta antigua →
    ruta configurada → PATH)."""
    root = root or str(project_root())
    exe = "scrcpy.exe" if os.name == "nt" else "scrcpy"
    for candidate in (
        os.path.join(root, "vendor", "scrcpy", exe),
        os.path.join(root, LEGACY_SCRCPY_DIR, exe),
    ):
        if os.path.exists(candidate):
            return candidate
    if configured and os.path.exists(configured):
        return configured
    return shutil.which("scrcpy") or configured or "scrcpy"


class ADBClient:
    """Asynchronous client for interacting with Android devices via ADB."""

    _vendor_bounced = False  # el servidor ADB se reinicia una sola vez por proceso

    def __init__(self, adb_path: str = None):
        self.queue_manager = DeviceQueueManager(self)
        root = str(project_root())
        self.adb_path = adb_path or resolve_adb_path(root)
        self._configure_vendor_keys(root)

    def _configure_vendor_keys(self, root_dir: Optional[str] = None):
        """Carga claves ADB adicionales (p. ej. la del proveedor de la granja) vía
        ADB_VENDOR_KEYS para que los dispositivos ya autorizados con esas claves
        aparezcan como `device` sin tener que aceptar el aviso en pantalla.

        Carga TODAS las claves privadas que encuentre en los directorios de claves
        (``keys/`` del proyecto y ``~/.socialcontrol/keys``), más ~/Downloads/adbkey. Así, si el
        proveedor entrega varias claves (p. ej. para distintos lotes de teléfonos),
        basta con dejar cada archivo en keys/ y se cargan solas al arrancar, sin tocar
        código. Respeta cualquier ADB_VENDOR_KEYS ya definido.

        Un archivo se considera clave privada si se llama `adbkey` o termina en
        `.adbkey` (se ignoran los `.pub`).
        """
        candidates = []
        try:
            if not root_dir:
                root_dir = str(project_root())

            home = os.path.expanduser("~")
            key_dirs = []
            if root_dir:
                key_dirs.append(os.path.join(root_dir, "keys"))
            key_dirs.append(str(user_home() / "keys"))

            def _is_private_key(fname: str) -> bool:
                low = fname.lower()
                if low.endswith(".pub"):
                    return False
                return low == "adbkey" or low.endswith(".adbkey")

            for d in key_dirs:
                try:
                    if os.path.isdir(d):
                        for fname in sorted(os.listdir(d)):
                            full = os.path.join(d, fname)
                            if os.path.isfile(full) and _is_private_key(fname):
                                candidates.append(full)
                except OSError:
                    pass
            # Compatibilidad: clave suelta del proveedor en Descargas
            candidates.append(os.path.join(home, "Downloads", "adbkey"))

            found = [p for p in candidates if os.path.isfile(p)]
            existing = os.environ.get("ADB_VENDOR_KEYS", "")
            parts = [p for p in existing.split(os.pathsep) if p]
            for p in found:
                if p not in parts:
                    parts.append(p)
            if parts:
                os.environ["ADB_VENDOR_KEYS"] = os.pathsep.join(parts)
                # Si el daemon ya estaba corriendo sin estas claves, reinícialo una
                # sola vez para que las cargue (los dispositivos ya autorizados con
                # ellas pasan a `device` sin aviso en pantalla).
                if found and not ADBClient._vendor_bounced:
                    ADBClient._vendor_bounced = True
                    import subprocess
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    try:
                        subprocess.run([self.adb_path, "kill-server"], timeout=10,
                                       creationflags=flags,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        subprocess.run([self.adb_path, "start-server"], timeout=15,
                                       creationflags=flags,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
        except Exception:
            # Nunca bloquear el arranque por la configuración de claves
            pass

    async def run_cmd(self, args: List[str]) -> Tuple[str, str, int]:
        """Executes an ADB command asynchronously."""
        cmd = [self.adb_path] + args
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await proc.communicate()
            return stdout.decode('utf-8', errors='ignore'), stderr.decode('utf-8', errors='ignore'), proc.returncode
        except Exception as e:
            return "", str(e), -1

    async def get_devices(self) -> List[str]:
        """Dynamically retrieves a list of connected device serials."""
        stdout, stderr, code = await self.run_cmd(["devices"])
        if code != 0:
            return []
        
        devices = []
        for line in stdout.splitlines():
            match = re.match(r"^([^\s]+)\s+device$", line.strip())
            if match:
                devices.append(match.group(1))
        return devices

    def get_devices_sync(self, timeout: float = 5.0) -> List[str]:
        """Synchronous variant of get_devices() for UI code that runs outside the asyncio loop."""
        import subprocess
        try:
            res = subprocess.run([self.adb_path, "devices"], capture_output=True, text=True, timeout=timeout,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            return []
        if res.returncode != 0:
            return []
        return [m.group(1) for line in res.stdout.splitlines()
                if (m := re.match(r"^([^\s]+)\s+device$", line.strip()))]

    async def connect_device(self, ip_port: str) -> Tuple[str, str, int]:
        """Connects to a device via IP and port (e.g. 192.168.1.100:5555)."""
        return await self.run_cmd(["connect", ip_port])

    async def disconnect_device(self, ip_port: str) -> Tuple[str, str, int]:
        """Disconnects from a device via IP and port."""
        return await self.run_cmd(["disconnect", ip_port])

    # --- API síncrona mínima (FlowEngine se ejecuta en un QThread) ---

    def _run_sync(self, args: List[str], timeout: float = 10.0) -> Tuple[str, str, int]:
        import subprocess
        try:
            res = subprocess.run([self.adb_path] + args, capture_output=True, text=True, timeout=timeout,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return res.stdout, res.stderr, res.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            return "", str(e), -1

    def _shell_sync(self, serial: str, *args: str) -> Tuple[str, str, int]:
        # Acciones lanzadas por el operador desde la consola (un dispositivo cada vez).
        ShellGuard.check_args(args, operator=True)
        return self._run_sync(["-s", serial, "shell", *args])

    def click(self, serial: str, x: int, y: int) -> Tuple[str, str, int]:
        return self._shell_sync(serial, "input", "tap", str(int(x)), str(int(y)))

    def send_keyevent(self, serial: str, keycode: int) -> Tuple[str, str, int]:
        return self._shell_sync(serial, "input", "keyevent", str(int(keycode)))

    def type_text(self, serial: str, text: str) -> Tuple[str, str, int]:
        if not text:
            return "", "", 0
        return self._shell_sync(serial, "input", "text", AsyncDeviceController._escape_adb_text(text))

    def get_device(self, serial: str) -> 'AsyncDeviceController':
        """Returns a controller bound to a specific device serial."""
        return AsyncDeviceController(self, serial)


class AsyncDeviceController:
    """Device-specific controller offering asynchronous control capabilities."""

    def __init__(self, client: ADBClient, serial: str):
        self.client = client
        self.serial = serial
        self._shell_proc = None
        self._shell_stdin = None

    async def ensure_persistent_shell(self):
        """Maintains a persistent live ADB shell process for sub-millisecond input execution."""
        if self._shell_proc is not None and self._shell_proc.returncode is None:
            return self._shell_stdin

        try:
            cmd = [self.client.adb_path, "-s", self.serial, "shell"]
            self._shell_proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            self._shell_stdin = self._shell_proc.stdin
            return self._shell_stdin
        except Exception:
            self._shell_proc = None
            self._shell_stdin = None
            return None

    async def fast_tap(self, x: int, y: int):
        """Sends input tap command over the persistent shell channel for zero-latency execution (<3ms)."""
        stdin = await self.ensure_persistent_shell()
        if stdin:
            try:
                stdin.write(f"input tap {x} {y}\n".encode('utf-8'))
                await stdin.drain()
                return
            except Exception:
                self._shell_proc = None
                self._shell_stdin = None
        await self.tap(x, y)

    async def fast_swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300):
        """Sends input swipe command over the persistent shell channel for zero-latency execution (<3ms)."""
        stdin = await self.ensure_persistent_shell()
        if stdin:
            try:
                stdin.write(f"input swipe {x1} {y1} {x2} {y2} {duration_ms}\n".encode('utf-8'))
                await stdin.drain()
                return
            except Exception:
                self._shell_proc = None
                self._shell_stdin = None
        await self.swipe(x1, y1, x2, y2, duration_ms)

    async def fast_keyevent(self, keycode: int):
        """Sends keyevent command over the persistent shell channel for zero-latency execution (<3ms)."""
        stdin = await self.ensure_persistent_shell()
        if stdin:
            try:
                stdin.write(f"input keyevent {keycode}\n".encode('utf-8'))
                await stdin.drain()
                return
            except Exception:
                self._shell_proc = None
                self._shell_stdin = None
        await self.keyevent(keycode)

    async def provision_farm_mode(self) -> bool:
        """Aplica el modo granja: pantalla siempre encendida, sin animaciones,
        orientación vertical fija. No altera resolución, densidad ni el navegador."""
        try:
            # 1. Mantener la pantalla encendida mientras está conectado a USB/corriente
            await self.shell("settings put global stay_on_while_plugged_in 3")
            await self.shell("settings put system screen_off_timeout 2147483647")

            # 2. Desbloquear la pantalla
            await self.keyevent(82)  # KEYCODE_MENU / desbloqueo

            # 3. Animaciones del sistema a cero
            await self.shell("settings put global window_animation_scale 0.0")
            await self.shell("settings put global transition_animation_scale 0.0")
            await self.shell("settings put global animator_duration_scale 0.0")

            # 4. Orientación vertical fija
            await self.shell("settings put system accelerometer_rotation 0")
            await self.shell("settings put system user_rotation 0")
            return True
        except Exception:
            return False

    async def deprovision_farm_mode(self) -> bool:
        """Resets the device back to normal settings from Modo Granja Pro."""
        try:
            await self.shell("wm size reset")
            await self.shell("wm density reset")
            await self.shell("settings put global policy_control null")
            await self.shell("settings put global stay_on_while_plugged_in 0")
            await self.shell("settings put system screen_off_timeout 60000")
            await self.shell("settings put global window_animation_scale 1.0")
            await self.shell("settings put global transition_animation_scale 1.0")
            await self.shell("settings put global animator_duration_scale 1.0")
            await self.shell("settings put system accelerometer_rotation 1")
            return True
        except Exception:
            return False

    async def run_cmd(self, args: List[str]) -> Tuple[str, str, int]:
        target_args = ["-s", self.serial] + args
        return await self.client.run_cmd(target_args)

    async def shell(self, cmd_str: str, operator: bool = False) -> Tuple[str, str, int]:
        """Ejecuta un comando de shell validado por ``ShellGuard`` (shlex para separar).

        Lanza ``ForbiddenCommandError`` si el comando viola la política de cumplimiento.
        Los comandos ``input`` solo se permiten con ``operator=True``.
        """
        import shlex
        ShellGuard.check(cmd_str, operator=operator)
        args = ["shell"] + shlex.split(cmd_str, posix=True)
        return await self.run_cmd(args)

    async def shell_raw(self, *args) -> Tuple[str, str, int]:
        """Ejecuta un comando con argumentos ya separados (API tipada interna).

        También pasa por ``ShellGuard``; los ``input`` de los métodos tipados
        (``tap``, ``swipe``, ``keyevent``) se consideran acciones de operador.
        """
        ShellGuard.check_args(args, operator=True)
        return await self.run_cmd(["shell"] + list(args))

    async def tap(self, x: int, y: int) -> Tuple[str, str, int]:
        return await self.shell_raw("input", "tap", str(x), str(y))

    async def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> Tuple[str, str, int]:
        return await self.shell_raw("input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms))

    async def dump_hierarchy(self) -> str:
        """Obtiene el volcado XML de la jerarquía de la interfaz usando uiautomator dump."""
        dump_file = "/data/local/tmp/uidump.xml"
        _, _, code = await self.shell_raw("uiautomator", "dump", dump_file)
        if code != 0:
            _, _, code = await self.shell_raw("uiautomator", "dump")
            if code != 0:
                return ""
            dump_file = "/sdcard/window_dump.xml"
        
        stdout, stderr, code = await self.shell_raw("cat", dump_file)
        if code == 0 and stdout:
            asyncio.create_task(self.shell_raw("rm", dump_file))
            return stdout
        return ""

    async def keyevent(self, keycode: int) -> Tuple[str, str, int]:
        return await self.shell_raw("input", "keyevent", str(keycode))

    async def open_url(self, url: str) -> Tuple[str, str, int]:
        # Try launching explicitly in Google Chrome to bypass any "Open with" chooser dialogs
        stdout, stderr, code = await self.shell_raw("am", "start", "-a", "android.intent.action.VIEW", "-d", url, "-p", "com.android.chrome")
        if code != 0 or "Error" in stdout or "Error" in stderr:
            # Fall back to default browser chooser if Chrome is not installed
            return await self.shell_raw("am", "start", "-a", "android.intent.action.VIEW", "-d", url)
        return stdout, stderr, code

    async def start_app(self, package_name: str) -> Tuple[str, str, int]:
        return await self.shell_raw("monkey", "-p", package_name, "-c", "android.intent.category.LAUNCHER", "1")

    async def stop_app(self, package_name: str) -> Tuple[str, str, int]:
        return await self.shell_raw("am", "force-stop", package_name)

    @staticmethod
    def _escape_adb_text(text: str) -> str:
        """Escapes special characters for ADB 'input text' command."""
        # Characters that need escaping in Android shell for `input text`
        special = set(' @#$%^&*(){}[]|\\;:\'\"<>?,/!~`')
        escaped = []
        for ch in text:
            if ch in special:
                escaped.append('\\' + ch)
            else:
                escaped.append(ch)
        return ''.join(escaped)

    async def type_text_fast(self, text: str):
        """Escribe el texto completo en una sola llamada ADB (acción de operador)."""
        if not text:
            return
        escaped = self._escape_adb_text(text)
        await self.shell_raw("input", "text", escaped)

    async def take_screenshot(self, output_path: str) -> bool:
        device_temp_path = f"/sdcard/screen_{self.serial}.png"
        stdout, stderr, code = await self.shell(f"screencap -p {device_temp_path}")
        if code == 0:
            stdout, stderr, code = await self.run_cmd(["pull", device_temp_path, output_path])
            if code == 0:
                await self.shell(f"rm {device_temp_path}")
                return True
        return False

    async def install_apk(self, apk_path: str, force: bool = False) -> Tuple[str, str, int]:
        """Installs an APK file on the device."""
        args = ["install"]
        if force:
            args.extend(["-r", "-d", "-t"])
        else:
            args.extend(["-r"])
        args.append(apk_path)
        return await self.run_cmd(args)

    async def is_lockscreen_disabled(self) -> bool:
        """Checks if lock screen / keyguard is disabled."""
        stdout, _, code = await self.shell_raw("settings", "get", "secure", "lockscreen.disabled")
        if code == 0 and stdout:
            return stdout.strip() == "1"
        return False

    async def get_screen_timeout(self) -> int:
        """Gets screen timeout duration in milliseconds."""
        stdout, _, code = await self.shell_raw("settings", "get", "system", "screen_off_timeout")
        if code == 0 and stdout:
            try:
                return int(stdout.strip())
            except ValueError:
                pass
        return -1

    async def set_device_usb(self) -> Tuple[str, str, int]:
        """Resets the ADB connection to USB mode for this device."""
        return await self.run_cmd(["usb"])

    async def get_clipboard_text(self) -> str:
        """Attempts to read the clipboard text from the device via ADB."""
        # Method 1: Try using clipper service if installed
        stdout, _, code = await self.shell_raw("am", "broadcast", "-a", "clipper.get")
        if code == 0 and "data=" in stdout:
            import re
            m = re.search(r'data="([^"]*)"', stdout)
            if m:
                return m.group(1)
        
        # Method 2: Try service call clipboard (older Android versions / fallback)
        stdout, _, code = await self.shell("service call clipboard 2")
        if code == 0 and stdout:
            try:
                clean_text = ""
                for line in stdout.splitlines():
                    if "0x000" in line or "Result:" in line or "0000" in line:
                        parts = line.split(":")[-1].strip().split()
                        for part in parts:
                            if len(part) == 8:
                                for offset in [4, 0]:
                                    char_hex = part[offset:offset+4]
                                    val = int(char_hex, 16)
                                    if 32 <= val <= 126 or val in [10, 13]:
                                        clean_text += chr(val)
                if clean_text:
                    return clean_text.strip()
            except Exception:
                pass
        return ""

    async def set_device_wallpaper(self, local_image_path: str) -> bool:
        """Pushes and sets the wallpaper on the device. Supports root silent method and non-root intent fallback."""
        device_temp_path = "/sdcard/wallpaper.png"
        stdout, stderr, code = await self.run_cmd(["push", local_image_path, device_temp_path])
        if code == 0:
            # 1. Try root copy method (silent, immediate)
            _, _, root_code = await self.shell("cp /sdcard/wallpaper.png /data/system/users/0/wallpaper")
            if root_code == 0:
                await self.shell("am broadcast -a android.intent.action.WALLPAPER_CHANGED")
                await self.shell("rm /sdcard/wallpaper.png")
                return True
            
            # 2. Non-root fallback: open the attachment dialog
            await self.shell("am start -a android.intent.action.ATTACH_DATA -t image/png -d file:///sdcard/wallpaper.png --es mimeType image/png")
            return True
        return False

    async def get_wifi_ip(self) -> str:
        """Retrieves the device's IP address on the wlan0 interface."""
        stdout, _, code = await self.shell("ip addr show wlan0")
        if code == 0 and stdout:
            import re
            m = re.search(r'inet\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})', stdout)
            if m:
                return m.group(1)
        # Fallback
        stdout, _, code = await self.shell("getprop dhcp.wlan0.ipaddress")
        if code == 0 and stdout.strip():
            return stdout.strip()
        return ""

    async def enable_tcpip_mode(self, port: int = 5555) -> Tuple[str, str, int]:
        """Starts ADB TCP/IP server on the specified port on the device."""
        return await self.run_cmd(["tcpip", str(port)])

    async def toggle_orientation(self) -> bool:
        """Toggles the screen rotation lock between Portrait and Landscape."""
        try:
            await self.shell("settings put system accelerometer_rotation 0")
            stdout, _, code = await self.shell("settings get system user_rotation")
            if code == 0 and stdout.strip() == "0":
                await self.shell("settings put system user_rotation 1")
            else:
                await self.shell("settings put system user_rotation 0")
            return True
        except Exception:
            return False
