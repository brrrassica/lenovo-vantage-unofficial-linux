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
    if caps["tool"] == "supergfxctl":
        res = subprocess.run(["supergfxctl", "-g"], capture_output=True, text=True)
        return res.stdout.strip().lower()
    elif caps["tool"] == "optimus-manager":
        res = subprocess.run(["optimus-manager", "--print-mode"], capture_output=True, text=True)
        mode = res.stdout.strip().lower()
        if "hybrid" in mode: return "hybrid"
        if "nvidia" in mode: return "dedicated"
        if "integrated" in mode: return "integrated"
        return "unknown"
    return "disabled"

VALID_DGPU_MODES = ("integrated", "hybrid", "dedicated")

def set_dgpu_mode(mode: str) -> bool:
    caps = detect_capabilities()
    tool = caps["tool"]
    if tool == "supergfxctl":
        try:
            subprocess.run(["supergfxctl", "-m", str(mode).capitalize()], check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"supergfxctl failed to set mode {mode!r}: {e}")
            return False
    if tool == "optimus-manager":
        mode = str(mode).lower()
        if mode not in VALID_DGPU_MODES:
            raise ValueError(f"Unsupported dGPU mode {mode!r} for optimus-manager")
        target = "nvidia" if mode == "dedicated" else mode
        try:
            subprocess.run(["optimus-manager", "--switch", target], check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"optimus-manager failed to switch to {mode!r}: {e}")
            return False
    # No GPU management tool available: report failure instead of silently
    # dropping the request.
    print("No GPU management tool available; cannot set dGPU mode")
    return False
