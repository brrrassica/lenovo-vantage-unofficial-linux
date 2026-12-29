import dbus
import dbus.service
import shutil

# Sane bounds for root-level hardware writes, enforced before any
# hardware-facing tool is invoked.
TDP_MIN_MW = 5000
TDP_MAX_MW = 120000
CLOCK_OFFSET_MIN = -200
CLOCK_OFFSET_MAX = 200

class VantageService(dbus.service.Object):
    BUS_NAME = "org.lenovo.Vantage"
    OBJ_PATH = "/org/lenovo/Vantage"

    def __init__(self, bus, engine=None):
        super().__init__(bus, self.OBJ_PATH)
        self.engine = engine

    @staticmethod
    def _variant_dict(data):
        """Convert a plain dict into an a{sv} D-Bus dictionary."""
        converted = {}
        for key, value in data.items():
            if isinstance(value, bool):
                converted[str(key)] = dbus.Boolean(value)
            elif isinstance(value, int):
                converted[str(key)] = dbus.Int32(value)
            elif isinstance(value, str):
                converted[str(key)] = dbus.String(value)
            elif isinstance(value, (list, tuple)):
                converted[str(key)] = dbus.Array(
                    [str(item) for item in value], signature="s"
                )
            else:
                converted[str(key)] = dbus.String(str(value))
        return dbus.Dictionary(converted, signature="sv")

    @dbus.service.method(BUS_NAME, in_signature="s", out_signature="b")
    def SetPowerMode(self, mode):
        from features.power import set_power_mode
        return bool(set_power_mode(str(mode)))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="s")
    def GetPowerMode(self):
        from features.power import get_power_mode
        return get_power_mode()

    @dbus.service.method(BUS_NAME, in_signature="s", out_signature="")
    def SetFanMode(self, mode):
        from features.fan import set_fan_mode
        set_fan_mode(str(mode))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="s")
    def GetFanMode(self):
        from features.fan import get_fan_mode
        return get_fan_mode()

    @dbus.service.method(BUS_NAME, in_signature="b", out_signature="")
    def SetConservation(self, enabled):
        from features.battery import set_conservation
        set_conservation(bool(enabled))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="b")
    def GetConservation(self):
        from features.battery import get_conservation
        return get_conservation()

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="s")
    def GetBatteryBackend(self):
        from features.battery import get_backend
        return get_backend() or "none"

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="a{sv}")
    def GetChargeThresholds(self):
        from features.battery import get_charge_thresholds
        return self._variant_dict(get_charge_thresholds())

    @dbus.service.method(BUS_NAME, in_signature="ii", out_signature="")
    def SetChargeThresholds(self, start, end):
        from features.battery import set_charge_thresholds
        set_charge_thresholds(int(start), int(end))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="a{sv}")
    def GetChargeBehaviour(self):
        from features.battery import get_charge_behaviour
        return self._variant_dict(get_charge_behaviour())

    @dbus.service.method(BUS_NAME, in_signature="s", out_signature="")
    def SetChargeBehaviour(self, mode):
        from features.battery import set_charge_behaviour
        set_charge_behaviour(str(mode))

    @dbus.service.method(BUS_NAME, in_signature="b", out_signature="")
    def SetUsbCharging(self, enabled):
        from features.battery import set_usb_charging
        set_usb_charging(bool(enabled))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="b")
    def GetUsbCharging(self):
        from features.battery import get_usb_charging
        return get_usb_charging()

    @dbus.service.method(BUS_NAME, in_signature="b", out_signature="b")
    def SetFnLock(self, state):
        from features.system import set_fn_lock
        return set_fn_lock(bool(state))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="b")
    def GetFnLock(self):
        from features.system import get_fn_lock
        return bool(get_fn_lock())

    @dbus.service.method(BUS_NAME, in_signature="b", out_signature="b")
    def SetFlipToStart(self, state):
        from features.system import set_flip_to_start
        return set_flip_to_start(bool(state))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="b")
    def GetFlipToStart(self):
        from features.system import get_flip_to_start
        return bool(get_flip_to_start())

    @dbus.service.method(BUS_NAME, in_signature="b", out_signature="b")
    def SetInstantBoot(self, state):
        from features.system import set_instant_boot
        return set_instant_boot(bool(state))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="b")
    def GetInstantBoot(self):
        from features.system import get_instant_boot
        return bool(get_instant_boot())

    @dbus.service.method(BUS_NAME, in_signature="iii", out_signature="b")
    def SetRyzenTdp(self, stapm, fast, slow):
        from features.power import set_ryzen_tdp
        values = (int(stapm), int(fast), int(slow))
        for name, value in zip(("stapm", "fast", "slow"), values):
            if not (TDP_MIN_MW <= value <= TDP_MAX_MW):
                raise ValueError(
                    f"{name} TDP {value} mW out of range "
                    f"({TDP_MIN_MW}-{TDP_MAX_MW} mW)"
                )
        return set_ryzen_tdp(*values)

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="a{sv}")
    def GetRyzenTdp(self):
        from features.power import get_ryzen_tdp
        tdp = get_ryzen_tdp()
        return dbus.Dictionary({
            "stapm": dbus.Int32(tdp["stapm"]),
            "fast": dbus.Int32(tdp["fast"]),
            "slow": dbus.Int32(tdp["slow"]),
            "supported": dbus.Boolean(tdp["supported"])
        }, signature='sv')

    @dbus.service.method(BUS_NAME, in_signature="s", out_signature="b")
    def SetDgpuMode(self, mode):
        from features.gpu import set_dgpu_mode
        return bool(set_dgpu_mode(str(mode)))

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="s")
    def GetDgpuMode(self):
        from features.gpu import get_dgpu_mode
        return get_dgpu_mode()

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="a{sv}")
    def GetSensors(self):
        from features.sensors import get_cpu_temp, get_gpu_temp, get_cpu_usage, get_gpu_usage, get_fan_rpm, get_gpu_fan_rpm
        from features.battery import get_battery_info
        
        info = {
            "cpu_temp": dbus.Double(get_cpu_temp()),
            "gpu_temp": dbus.Double(get_gpu_temp()),
            "cpu_usage": dbus.Double(get_cpu_usage()),
            "gpu_usage": dbus.Double(get_gpu_usage()),
            "fan_rpm": dbus.Int32(get_fan_rpm())
        }
        # Only report a GPU fan when the backend actually exposes a second
        # fan; otherwise the GUI would fabricate one from the CPU fan
        # reading (issue #58).
        gpu_fan = get_gpu_fan_rpm()
        if gpu_fan is not None:
            info["gpu_fan_rpm"] = dbus.Int32(gpu_fan)
        
        bat_info = get_battery_info()
        for k, v in bat_info.items():
            if isinstance(v, int):
                info[f"bat_{k}"] = dbus.Int32(v)
            elif isinstance(v, float):
                info[f"bat_{k}"] = dbus.Double(v)
            else:
                info[f"bat_{k}"] = dbus.String(v)
                
        return dbus.Dictionary(info, signature='sv')

    @dbus.service.method(BUS_NAME, in_signature="", out_signature="a{sa{sv}}")
    def GetAllCapabilities(self):
        from features.power import detect_capabilities as cap_power
        from features.gpu import detect_capabilities as cap_gpu
        from features.fan import detect_capabilities as cap_fan
        from features.battery import (
            detect_capabilities as cap_bat,
            detect_charge_capabilities as cap_charge,
        )
        from features.system import detect_capabilities as cap_sys
        from features.sensors import detect_capabilities as cap_sens
        from features.rgb import detect_capabilities as cap_rgb
        from features.overclock import detect_capabilities as cap_oc

        def dict_to_dbus(d):
            return dbus.Dictionary({
                "supported": dbus.Boolean(d.get("supported", False)),
                "partial": dbus.Boolean(d.get("partial", False)),
                "reason": dbus.String(d.get("reason", "")),
                # Backend tool name ("" when none); lets the GUI derive
                # partial-capability warnings instead of hardcoding one
                # tool (issue #56).
                "tool": dbus.String(str(d.get("tool", "") or ""))
            }, signature='sv')

        bat_cap = cap_bat()
        usb_ok = bool(bat_cap.get("usb_charging", False))
        ryzenadj_ok = shutil.which("ryzenadj") is not None

        return dbus.Dictionary({
            "power": dict_to_dbus(cap_power()),
            "ryzenadj": dict_to_dbus({
                "supported": ryzenadj_ok,
                "partial": False,
                "reason": "" if ryzenadj_ok else "ryzenadj binary not found",
            }),
            "gpu": dict_to_dbus(cap_gpu()),
            "fan": dict_to_dbus(cap_fan()),
            "battery": dict_to_dbus(bat_cap),
            "charge_control": dict_to_dbus(cap_charge()),
            "usb_charging": dict_to_dbus({
                "supported": usb_ok,
                "partial": False,
                "reason": "" if usb_ok else "VPC usb_charging node not found",
            }),
            "system": dict_to_dbus(cap_sys()),
            "sensors": dict_to_dbus(cap_sens()),
            "rgb": dict_to_dbus(cap_rgb()),
            "overclock": dict_to_dbus(cap_oc())
        }, signature='sa{sv}')

    @dbus.service.method(BUS_NAME, in_signature="ii", out_signature="b")
    def SetGpuClocks(self, core, mem):
        from features.overclock import set_gpu_clocks
        core, mem = int(core), int(mem)
        for name, value in (("core", core), ("memory", mem)):
            if not (CLOCK_OFFSET_MIN <= value <= CLOCK_OFFSET_MAX):
                raise ValueError(
                    f"{name} clock offset {value} MHz out of range "
                    f"({CLOCK_OFFSET_MIN}-{CLOCK_OFFSET_MAX} MHz)"
                )
        return set_gpu_clocks(core, mem)

    @dbus.service.method(BUS_NAME, in_signature="ss", out_signature="b")
    def SetRgbMode(self, mode, color):
        from features.rgb import set_rgb_mode
        return set_rgb_mode(str(mode), str(color))

    @dbus.service.method(BUS_NAME, in_signature="sa{ss}", out_signature="")
    def SetAutomationRule(self, event_name, rule_dict):
        if self.engine is None:
            raise dbus.DBusException("Automation engine not initialized")
        rules = dict(self.engine.rules)
        rules[str(event_name)] = {str(k): str(v) for k, v in rule_dict.items()}
        if not self.engine.save_rules(rules):
            raise dbus.DBusException(f"Failed to save automation rule for {event_name}")

    @dbus.service.method(BUS_NAME, in_signature="s", out_signature="a{ss}")
    def GetAutomationRule(self, event_name):
        import json
        from pathlib import Path
        CONFIG_FILE = "/etc/lenovo-vantage/automation.json"
        try:
            if Path(CONFIG_FILE).exists():
                rules = json.loads(Path(CONFIG_FILE).read_text())
                return dbus.Dictionary({k: dbus.String(v) for k, v in rules.get(str(event_name), {}).items()}, signature='ss')
        except Exception:
            pass
        return dbus.Dictionary({}, signature='ss')
