"""Volume, screen brightness and a status readout (PRD FR-17). Nothing to install: volume uses
Windows Core Audio through comtypes, brightness uses WMI through pywin32, status uses psutil."""
from ctypes import POINTER, c_float, c_int, c_uint, c_void_p, cast
from typing import Any

import comtypes
import psutil
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

STEP = 10  # percent, for "up" and "down"


# ---- Core Audio: only the methods up to the ones used (a COM vtable prefix is enough) -------
class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [  # noqa: RUF012  (comtypes reads this class attribute)
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint), (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint), (["in"], c_float), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetMute", (["in"], c_int), (["in"], POINTER(GUID))),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(c_int))),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], c_uint),  # noqa: RUF012
                           (["in"], c_void_p), (["out"], POINTER(c_void_p)))]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [  # noqa: RUF012  (comtypes reads this class attribute)
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int), (["in"], c_uint), (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int), (["in"], c_int),
                  (["out"], POINTER(POINTER(IMMDevice)))),
    ]


def speaker():
    comtypes.CoInitialize()  # tools run on worker threads; harmless if already done
    devices = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"),
                                        IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
    device = devices.GetDefaultAudioEndpoint(0, 1)  # speakers, multimedia
    return cast(device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None),
                POINTER(IAudioEndpointVolume))


def volume() -> tuple[int, bool]:
    s = speaker()
    return round(s.GetMasterVolumeLevelScalar() * 100), bool(s.GetMute())


def wmi():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    return win32com.client.GetObject(r"winmgmts:\\.\root\WMI")


def brightness() -> int | None:
    """The built-in screen's brightness; None for external monitors, which WMI can't reach."""
    try:
        return next(int(m.CurrentBrightness) for m in wmi().InstancesOf("WmiMonitorBrightness"))
    except Exception:  # noqa: BLE001  (COM and WMI raise many error types)
        return None


def target(raw: Any, now: int) -> int:
    """'up', 'down', '40' or 40 -> the new level, 0-100."""
    word = str(raw).strip().lower().rstrip("%")
    if word in ("up", "louder", "brighter"):
        return min(100, now + STEP)
    if word in ("down", "quieter", "softer", "dimmer"):
        return max(0, now - STEP)
    try:
        return max(0, min(100, round(float(word))))
    except ValueError:
        raise ValueError(f"I didn't understand the level '{raw}'; say a number, up or down") from None


def result(tool: str, ok: bool, text: str) -> ToolResult:
    return ToolResult(tool_name=tool, success=ok, content=text)


@ToolRegistry.register("set_volume")
class SetVolumeTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="set_volume",
                        description="Set the speaker volume: a number 0-100, up, down, mute or unmute.",
                        parameters={"type": "object", "required": ["level"],
                                    "properties": {"level": {"type": "string"}}},
                        category="system", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        level = str(p.get("level", "")).strip().lower()
        try:
            s = speaker()
            if level in ("mute", "unmute"):
                s.SetMute(int(level == "mute"), None)
                return result("set_volume", True, "Muted." if level == "mute" else "Sound back on.")
            new = target(level, round(s.GetMasterVolumeLevelScalar() * 100))
            s.SetMasterVolumeLevelScalar(new / 100, None)
            s.SetMute(0, None)
            return result("set_volume", True, f"Volume at {new} percent.")
        except ValueError as exc:
            return result("set_volume", False, str(exc))
        except Exception as exc:  # noqa: BLE001  (COM and WMI raise many error types)
            return result("set_volume", False, f"I couldn't reach the speakers ({exc}).")


@ToolRegistry.register("set_brightness")
class SetBrightnessTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="set_brightness",
                        description="Set the laptop screen brightness: a number 0-100, up or down.",
                        parameters={"type": "object", "required": ["level"],
                                    "properties": {"level": {"type": "string"}}},
                        category="system", timeout_seconds=15)

    def execute(self, **p: Any) -> ToolResult:
        now = brightness()
        if now is None:
            return result("set_brightness", False,
                          "Windows doesn't let me change this screen's brightness; only the laptop's own screen can be set.")
        try:
            new = target(p.get("level", ""), now)
            for m in wmi().InstancesOf("WmiMonitorBrightnessMethods"):
                # late-bound m.WmiSetBrightness(0, new) is refused ("Invalid parameter"); pass typed args
                args = m.Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
                args.Properties_.Item("Timeout").Value = 0
                args.Properties_.Item("Brightness").Value = new
                m.ExecMethod_("WmiSetBrightness", args)
            return result("set_brightness", True, f"Brightness at {new} percent.")
        except ValueError as exc:
            return result("set_brightness", False, str(exc))
        except Exception as exc:  # noqa: BLE001  (COM and WMI raise many error types)
            return result("set_brightness", False, f"I couldn't change the brightness ({exc}).")


def battery() -> dict | None:
    b = psutil.sensors_battery()
    if b is None:
        return None
    left = b.secsleft if b.secsleft not in (psutil.POWER_TIME_UNKNOWN, psutil.POWER_TIME_UNLIMITED) else None
    return {"percent": round(b.percent), "plugged": bool(b.power_plugged),
            "minutes_left": None if left is None else left // 60}


@ToolRegistry.register("system_status")
class SystemStatusTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="system_status",
                        description="Battery (percent, charging, time left), volume, brightness, CPU and RAM use.",
                        parameters={"type": "object", "properties": {}}, category="system",
                        timeout_seconds=15)

    def execute(self, **p: Any) -> ToolResult:
        parts = []
        b = battery()
        if b:
            left = f", about {b['minutes_left']} minutes left" if b["minutes_left"] else ""
            parts.append(f"Battery {b['percent']}%, {'charging' if b['plugged'] else 'on battery'}{left}")
        try:
            vol, muted = volume()
            parts.append(f"volume {vol}%{' (muted)' if muted else ''}")
        except Exception:  # noqa: BLE001, S110  (no speaker: leave volume out)
            pass
        if (lvl := brightness()) is not None:
            parts.append(f"brightness {lvl}%")
        mem = psutil.virtual_memory()
        parts.append(f"CPU {psutil.cpu_percent(interval=0.3):.0f}%, "
                     f"RAM {(mem.total - mem.available) / 2**30:.1f} of {mem.total / 2**30:.0f} GB")
        return result("system_status", True, "; ".join(parts) + ".")
