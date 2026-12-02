"""Hardware capability declarations and verified model identifiers for Gigabyte G6 KF."""

from engine.core.types import DeviceCapabilities

CLEVO_OEM_VENDOR_ID = '1558'
G6_KF_PCI_SUBSYS = 'A5531558'

COMPATIBLE_HOST_TAGS = (
    'GIGABYTE',
    'CLEVO',
    'SAGER',
    'XMG',
    'SCHENKER',
    'SYSTEM76',
    'TUXEDO',
    'THUNDEROBOT',
    'MECHREVO',
    'COLORFUL',
)

G6_KF_CAPS = DeviceCapabilities(
    single_zone_rgb=True,
    per_key_rgb=False,
    multi_zone_rgb=False,
    lightbar=False,
    hardware_brightness=True,
    hardware_power_toggle=True,
    hardware_color_readback=False,
    software_effects=True,
    native_clevo_effects=True,
)

SUPPORTED_OPERATIONS = (
    'Host & keyboard hardware detection (SMBIOS, PCI 1558, ACPI PNP0C14)',
    'Master backlight controller enable / disable (SCMD 0x67 -> 0xE007F001 / 0xE0003001)',
    'Single-zone 24-bit RGB colour output (0-255 per channel, BRG packed 0xF0BBRRGG)',
    'Hardware brightness control (0-100% -> 0xF40000xx) + software brightness scaling',
    'Backlight ON / OFF toggle & safe default/reset colour',
    'Firmware spec & BIOS feature queries (0x0D PK0D, 0x52 PSF1, 0x60)',
    '60 software-driven effects across 11 categories (including 9 Native CLEVO equivalents)',
    'Cycle-synced Random Colour & Win32 RawInput typing-reactive effects',
)

UNSUPPORTED_OPERATIONS = (
    'Per-key individual LED addressing (hardware has single-zone backlight only)',
    'Independent 3-zone (Left/Mid/Right) keyboard colours (G6 KF EC maps single global zone)',
    'Chassis lightbar / logo LEDs (absent on G6 KF)',
    'Reliable physical LED colour readback (EC RAM3 mirror bytes 0xFE0B0380 are stale after boot)',
)
