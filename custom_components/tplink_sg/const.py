"""Constants."""

from typing import Final

DOMAIN: Final = "tplink_sg"
MANUFACTURER: Final = "TP-Link"

CONF_SCAN_INTERVAL: Final = "scan_interval"
DEFAULT_SCAN_INTERVAL: Final = 30
VLAN_INTERVAL: Final = 300

ATTR_PORT: Final = "port"
ATTR_TAGGED: Final = "tagged_vlans"
ATTR_TAGGED_PORTS = "tagged_ports"
ATTR_UNTAGGED: Final = "untagged_vlan"
ATTR_VLAN_ID: Final = "vlan_id"
MAX_VLAN_ID: Final = 4094
