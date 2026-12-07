"""OpenJBL — native Linux USB-HID controller for compatible JBL headphones and earbuds."""

from .version import VERSION_INFO, __version__, get_display_version

APP_NAME = "OpenJBL"
APP_ID = "openjbl"
VID = 0x0ECB
KNOWN_USB_MODELS: dict[int, str] = {
    0x20FD: "JBL Tour Pro 3",
}
UDEV_RULE_NAME = "99-openjbl.rules"
