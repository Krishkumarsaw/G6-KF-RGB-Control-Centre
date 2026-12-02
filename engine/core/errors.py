"""Typed exception hierarchy for the independent keyboard RGB engine."""


class EngineError(Exception):
    """Base error for all independent keyboard engine failures."""


class ValidationError(EngineError, ValueError):
    """Raised when an input colour, brightness, speed, or parameter is invalid."""


class HardwareNotFoundError(EngineError):
    """Raised when compatible keyboard / ACPI hardware is absent."""


class PrivilegeError(EngineError, PermissionError):
    """Raised when the Windows session lacks administrator access for hardware I/O."""


class TransportError(EngineError):
    """Raised when an OS/ACPI/WMI transport call fails or times out."""


class CommandRejectedError(EngineError):
    """Raised when the firmware or safety validator rejects a hardware command."""
