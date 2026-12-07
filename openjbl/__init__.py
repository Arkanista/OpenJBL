"""OpenJBL — native Linux USB-HID controller for compatible JBL headphones and earbuds."""

__version__ = "0.1.0"

APP_NAME = "OpenJBL"
APP_ID = "openjbl"
VID = 0x0ECB
KNOWN_USB_MODELS: dict[int, str] = {
    0x20FD: "JBL Tour Pro 3",
}
UDEV_RULE_NAME = "99-openjbl.rules"
