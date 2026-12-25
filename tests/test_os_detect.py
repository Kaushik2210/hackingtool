import platform
from pathlib import Path

from hackingtool import os_detect


def test_detect_survives_unreadable_os_release(monkeypatch):
    # /etc/os-release is normally world-readable, but a hardened/minimal
    # container, an SELinux denial, or a bad mount can leave it present but
    # unreadable. detect() runs at import time (CURRENT_OS), so an unhandled
    # PermissionError here crashes the whole app before any command runs.
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(os_detect, "shutil", os_detect.shutil)

    def fake_read_text(self, *args, **kwargs):
        # Compare with forward slashes: WindowsPath renders str(self) with
        # backslashes, so a literal "/etc/os-release" comparison would silently
        # never match on Windows and this fake would mask the real bug.
        name = str(self).replace("\\", "/")
        if name == "/proc/version":
            raise FileNotFoundError()
        if name in ("/etc/os-release", "/usr/lib/os-release"):
            raise PermissionError("Permission denied")
        return ""

    monkeypatch.setattr(Path, "read_text", fake_read_text)

    info = os_detect.detect()

    assert info.system == "linux"
    assert info.distro_id == ""
    assert info.distro_version == ""
