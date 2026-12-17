import glob
from pathlib import Path

VPC_GLOB = "/sys/bus/platform/devices/VPC2004:*"
THINKPAD_BASE = Path("/sys/devices/platform/thinkpad_acpi")
POWER_SUPPLY_BASE = "/sys/class/power_supply"

# Generic power_supply ABI first, legacy ThinkPad aliases second.
START_THRESHOLD_FILES = ("charge_control_start_threshold", "charge_start_threshold")
END_THRESHOLD_FILES = ("charge_control_end_threshold", "charge_stop_threshold")
BEHAVIOUR_FILE = "charge_behaviour"
CHARGE_BEHAVIOURS = ("auto", "inhibit-charge", "force-discharge")

# VPC-compatible presets. Custom ThinkPad thresholds remain untouched when
# they already represent a capped charge.
CONSERVATION_START = 75
CONSERVATION_END = 80
FULL_START = 0
FULL_END = 100


def get_vpc_path():
    vpc_paths = glob.glob(VPC_GLOB)
    return vpc_paths[0] if vpc_paths else None


def get_battery_path():
    """Return the first battery power_supply, whatever it enumerates as."""
    base = Path(POWER_SUPPLY_BASE)
    try:
        supplies = sorted(base.iterdir())
    except OSError:
        return None
    # Explicit BAT* names first for compatibility, then any supply that
    # reports type "Battery" (covers e.g. CMB0 on some models).
    for supply in supplies:
        if supply.name.startswith("BAT"):
            return str(supply)
    for supply in supplies:
        try:
            if (supply / "type").read_text().strip().lower() == "battery":
                return str(supply)
        except OSError:
            continue
    return None


def is_thinkpad():
    return THINKPAD_BASE.exists() or bool(glob.glob("/sys/bus/platform/devices/thinkpad_acpi"))


def _first_existing(base, names):
    for name in names:
        path = Path(base) / name
        if path.exists():
            return str(path)
    return None


def get_charge_threshold_paths():
    bat = get_battery_path()
    if not bat:
        return None, None
    return (
        _first_existing(bat, START_THRESHOLD_FILES),
        _first_existing(bat, END_THRESHOLD_FILES),
    )


def get_charge_behaviour_path():
    bat = get_battery_path()
    return _first_existing(bat, (BEHAVIOUR_FILE,)) if bat else None


def get_backend():
    """Return 'vpc', 'thinkpad' or None for the battery-control backend."""
    vpc = get_vpc_path()
    if vpc and Path(f"{vpc}/conservation_mode").exists():
        return "vpc"

    start_path, end_path = get_charge_threshold_paths()
    if start_path or end_path or get_charge_behaviour_path():
        return "thinkpad"
    return None


def _read_int(path, default=None):
    try:
        return int(Path(path).read_text().strip())
    except (FileNotFoundError, ValueError):
        return default


def detect_charge_capabilities() -> dict:
    start_path, end_path = get_charge_threshold_paths()
    behaviour_path = get_charge_behaviour_path()

    if start_path and end_path:
        return {
            "supported": True,
            "partial": False,
            "reason": "ThinkPad EC charge thresholds available",
        }
    if behaviour_path:
        return {
            "supported": True,
            "partial": True,
            "reason": "ThinkPad EC charge behaviour available; thresholds missing",
        }
    if is_thinkpad():
        return {
            "supported": False,
            "partial": False,
            "reason": "ThinkPad EC detected; no charge control interface",
        }
    return {
        "supported": False,
        "partial": False,
        "reason": "No battery charge-control interface found",
    }


def detect_capabilities() -> dict:
    vpc = get_vpc_path()
    conservation = vpc is not None and Path(f"{vpc}/conservation_mode").exists()
    if not conservation:
        # ThinkPad EC charge control is the conservation fallback backend.
        # Support is gated on the control nodes the setters use, never on
        # how the battery itself enumerates.
        conservation = bool(detect_charge_capabilities()["supported"])
    usb_charging = vpc is not None and Path(f"{vpc}/usb_charging").exists()

    flags = {"conservation": conservation, "usb_charging": usb_charging}
    if not conservation and not usb_charging:
        return {
            "supported": False,
            "partial": False,
            "reason": "No battery conservation or USB charging interface",
            **flags,
        }

    missing = [name for name, ok in flags.items() if not ok]
    return {
        "supported": True,
        "partial": bool(missing),
        "reason": "; ".join(f"{name} control not available" for name in missing)
                  if missing else "Battery conservation and USB charging available",
        **flags,
    }


def get_charge_thresholds() -> dict:
    start_path, end_path = get_charge_threshold_paths()
    if not start_path or not end_path:
        return {"supported": False, "start": FULL_START, "end": FULL_END}

    start = _read_int(start_path)
    end = _read_int(end_path)
    if start is None or end is None:
        return {"supported": False, "start": FULL_START, "end": FULL_END}
    return {"supported": True, "start": start, "end": end}


def set_charge_thresholds(start, end) -> None:
    """Set ThinkPad EC charge start/stop thresholds."""
    start = int(start)
    end = int(end)

    if not 0 <= start <= 99:
        raise ValueError("Start threshold must be between 0 and 99")
    if not 1 <= end <= 100:
        raise ValueError("End threshold must be between 1 and 100")
    if start and start > end:
        raise ValueError("Start threshold cannot be higher than end threshold")

    start_path, end_path = get_charge_threshold_paths()
    if not start_path or not end_path:
        raise FileNotFoundError("ThinkPad charge threshold interface not found")

    current = get_charge_thresholds()
    if not current["supported"]:
        Path(start_path).write_text(str(start))
        Path(end_path).write_text(str(end))
    elif end > current["end"]:
        # Raise the stop threshold first so an existing lower stop value does
        # not reject a higher start value.
        Path(end_path).write_text(str(end))
        try:
            Path(start_path).write_text(str(start))
        except Exception:
            Path(end_path).write_text(str(current["end"]))
            raise
    else:
        # Lower the start threshold first, then lower the stop threshold.
        Path(start_path).write_text(str(start))
        try:
            Path(end_path).write_text(str(end))
        except Exception:
            Path(start_path).write_text(str(current["start"]))
            raise

    result = get_charge_thresholds()
    if result["start"] != start or result["end"] != end:
        raise RuntimeError(
            f"EC rejected thresholds: got {result['start']}/{result['end']}, "
            f"expected {start}/{end}"
        )


def get_charge_behaviour() -> dict:
    path = get_charge_behaviour_path()
    if not path:
        return {"supported": False, "mode": "", "modes": []}

    try:
        tokens = Path(path).read_text().strip().split()
    except FileNotFoundError:
        return {"supported": False, "mode": "", "modes": []}

    modes = [token.strip("[]") for token in tokens if token.strip("[]")]
    active = ""
    # Some firmware implementations only report the active mode after a write.
    # The ThinkPad power_supply driver uses these three generic ABI modes.
    if len(modes) == 1 and modes[0] in CHARGE_BEHAVIOURS:
        active = modes[0]
        modes = list(CHARGE_BEHAVIOURS)
    for token in tokens:
        if token.startswith("[") and token.endswith("]"):
            active = token.strip("[]")
            break
    if not active and modes:
        active = modes[0]

    return {"supported": bool(modes), "mode": active, "modes": modes}


def set_charge_behaviour(mode) -> None:
    """Set ThinkPad EC charge behaviour: auto/inhibit-charge/force-discharge."""
    mode = str(mode).strip()
    info = get_charge_behaviour()
    if not info["supported"]:
        raise FileNotFoundError("ThinkPad charge behaviour interface not found")
    if mode not in info["modes"]:
        raise ValueError(
            f"Unsupported charge behaviour {mode!r}; available: {', '.join(info['modes'])}"
        )

    Path(get_charge_behaviour_path()).write_text(mode)
    if get_charge_behaviour()["mode"] != mode:
        raise RuntimeError(f"EC rejected charge behaviour {mode!r}")


def set_conservation(enabled: bool) -> None:
    vpc = get_vpc_path()
    if vpc and Path(f"{vpc}/conservation_mode").exists():
        Path(f"{vpc}/conservation_mode").write_text("1" if enabled else "0")
        return

    if get_backend() != "thinkpad":
        raise FileNotFoundError("No battery conservation interface found")

    thresholds = get_charge_thresholds()
    if thresholds["supported"]:
        if enabled:
            end = thresholds["end"]
            if end >= FULL_END or end < 1:
                end = CONSERVATION_END
            start = thresholds["start"]
            if start <= 0 or start > end:
                start = CONSERVATION_START if CONSERVATION_START <= end else end
            set_charge_thresholds(start, end)
        else:
            set_charge_thresholds(FULL_START, FULL_END)

    behaviour = get_charge_behaviour()
    if behaviour["supported"]:
        if enabled and behaviour["mode"] == "force-discharge" and "auto" in behaviour["modes"]:
            set_charge_behaviour("auto")
        elif not enabled and behaviour["mode"] in ("inhibit-charge", "force-discharge") and "auto" in behaviour["modes"]:
            set_charge_behaviour("auto")
        elif enabled and not thresholds["supported"] and "inhibit-charge" in behaviour["modes"]:
            set_charge_behaviour("inhibit-charge")


def get_conservation() -> bool:
    vpc = get_vpc_path()
    if vpc and Path(f"{vpc}/conservation_mode").exists():
        try:
            return Path(f"{vpc}/conservation_mode").read_text().strip() == "1"
        except FileNotFoundError:
            return False

    behaviour = get_charge_behaviour()
    if behaviour["supported"] and behaviour["mode"] == "inhibit-charge":
        return True

    thresholds = get_charge_thresholds()
    return thresholds["supported"] and thresholds["end"] < FULL_END


def get_usb_charging() -> bool:
    vpc = get_vpc_path()
    if not vpc:
        return False
    try:
        return Path(f"{vpc}/usb_charging").read_text().strip() == "1"
    except FileNotFoundError:
        return False


def set_usb_charging(enabled: bool) -> None:
    vpc = get_vpc_path()
    if not vpc:
        raise FileNotFoundError("VPC device not found")
    Path(f"{vpc}/usb_charging").write_text("1" if enabled else "0")


def get_battery_info() -> dict:
    bat_path = get_battery_path()
    if not bat_path:
        return {}
    p = Path(bat_path)

    def read_safe(file, default=0, is_int=True):
        try:
            val = (p / file).read_text().strip()
            return int(val) if is_int else val
        except (FileNotFoundError, ValueError):
            return default

    energy_now = read_safe("energy_now") or read_safe("charge_now")
    energy_full = read_safe("energy_full") or read_safe("charge_full")
    energy_design = read_safe("energy_full_design") or read_safe("charge_full_design")

    # Always a float so bat_health has a stable D-Bus type (dbus.Double).
    health = round((energy_full / energy_design * 100), 1) if energy_design and energy_full else 0.0

    return {
        "capacity":    read_safe("capacity"),
        "status":      read_safe("status", default="Unknown", is_int=False),
        "energy_now":  energy_now,
        "energy_full": energy_full,
        "power_now":   read_safe("power_now"),
        "health":      health
    }
