"""Windows ACPI-WMI constants for Clevo / Gigabyte PNP0C14 interfaces."""

# Standard Clevo/Insyde ACPI-WMI method block GUID (DSDT \_SB.WMI_._WDG -> WMBB)
CLEVO_WMI_METHOD_GUID = 'ABBC0F6D-8EA1-11D1-00A0-C90629100000'
CLEVO_WMI_METHOD_NAME = 'WMBB'
CLEVO_WMI_DEFAULT_INSTANCE = r'ACPI\PNP0C14\0_0'

# Legacy ROOT\WMI MOF class mapping (present only when clevomof.dll is registered)
ROOT_WMI_NAMESPACE = r'root\WMI'
ROOT_WMI_CLASS = 'CLEVO_GET'
ROOT_WMI_METHOD = 'SetKBLED'
