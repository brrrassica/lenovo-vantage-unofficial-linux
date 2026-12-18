import subprocess
import shutil

def detect_capabilities() -> dict:
    if shutil.which("supergfxctl"):
        return {"supported": True, "partial": False, "reason": "supergfxctl available", "tool": "supergfxctl"}
    elif shutil.which("optimus-manager"):
        return {"supported": True, "partial": True, "reason": "optimus-manager available", "tool": "optimus-manager"}
    return {"supported": False, "partial": False, "reason": "No GPU management tool found", "tool": None}

def get_dgpu_mode() -> str:
    caps = detect_capabilities()
    try:
        if caps["tool"] == "supergfxctl":
            res = subprocess.run(["supergfxctl", "-g"], capture_output=True, text=True, timeout=5)
            mode = res.stdout.strip().lower()
            if mode in ("asusmuxdgpu", "vfio"): return "dedicated"
            if mode == "integrated": return "integrated"
            if mode == "hybrid": return "hybrid"
            return "unknown"
        elif caps["tool"] == "optimus-manager":
            res = subprocess.run(["optimus-manager", "--print-mode"], capture_output=True, text=True, timeout=5)
            mode = res.stdout.strip().lower()
            if "hybrid" in mode: return "hybrid"
            if "nvidia" in mode: return "dedicated"
            if "integrated" in mode: return "integrated"
            return "unknown"
    except (subprocess.TimeoutExpired, OSError) as e:
        # A hung tool must never block the daemon's GLib/D-Bus loop.
        print(f"dGPU mode query failed: {e}")
        return "unknown"
    return "disabled"

VALID_DGPU_MODES = ("integrated", "hybrid", "dedicated")

# supergfxctl has no "Dedicated" mode; the dGPU-only profile is AsusMuxDgpu.
SUPERGXCTL_MODE_MAP = {"integrated": "Integrated", "hybrid": "Hybrid", "dedicated": "AsusMuxDgpu"}

def set_dgpu_mode(mode: str) -> bool:
    caps = detect_capabilities()
    tool = caps["tool"]
    if tool == "supergfxctl":
        mode = str(mode).lower()
        if mode not in SUPERGXCTL_MODE_MAP:
            raise ValueError(f"Unsupported dGPU mode {mode!r} for supergfxctl")
        try:
            subprocess.run(["supergfxctl", "-m", SUPERGXCTL_MODE_MAP[mode]], check=True, timeout=10)
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as e:
            print(f"supergfxctl failed to set mode {mode!r}: {e}")
            return False
    if tool == "optimus-manager":
        mode = str(mode).lower()
        if mode not in VALID_DGPU_MODES:
            raise ValueError(f"Unsupported dGPU mode {mode!r} for optimus-manager")
        target = "nvidia" if mode == "dedicated" else mode
        try:
            subprocess.run(["optimus-manager", "--switch", target], check=True, timeout=10)
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as e:
            print(f"optimus-manager failed to switch to {mode!r}: {e}")
            return False
    # No GPU management tool available: report failure instead of silently
    # dropping the request.
    print("No GPU management tool available; cannot set dGPU mode")
    return False
