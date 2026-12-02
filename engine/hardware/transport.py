"""Abstract hardware transport contract."""

from abc import ABC, abstractmethod
from typing import Optional

from engine.core.types import DeviceCapabilities


class HardwareTransport(ABC):
    """Low-level OS/ACPI/WMI transport used by HardwareWorker."""

    name: str = 'abstract'

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the interface appears present on this host (non-intrusive)."""

    @abstractmethod
    def open(self) -> None:
        """Open handles / connections to the hardware interface."""

    @abstractmethod
    def close(self) -> None:
        """Release all native OS handles cleanly."""

    @abstractmethod
    def is_open(self) -> bool:
        """Return True if transport is currently open and ready."""

    @abstractmethod
    def execute_u32(self, method_id: int, arg: int) -> int:
        """Execute a verified WMBB/SCMD/GCMD method with a 32-bit argument and return u32 status."""

    @abstractmethod
    def query_buffer(self, method_id: int, arg: int = 0) -> bytes:
        """Execute a verified read-only method (e.g. 0x0D) returning a firmware byte buffer."""

    def send_led_payload(self, payload_u32: int) -> int:
        """Send a validated SCMD 0x67 LED payload."""
        from engine.protocols.clevo_ec import CMD_KB_LED, validate_safe_led_payload

        safe = validate_safe_led_payload(payload_u32)
        return self.execute_u32(CMD_KB_LED, safe)

    def capabilities(self) -> DeviceCapabilities:
        """Report transport-level capabilities."""
        return DeviceCapabilities()

    def last_instance_name(self) -> Optional[str]:
        """Return the active OS device/WMI instance path if known."""
        return None
