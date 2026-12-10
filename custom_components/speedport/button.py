from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .speedport_api import Speedport

from .const import DOMAIN
from .device import SpeedportEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    buttons = [
        SpeedportReconnectButton(hass, coordinator),
        SpeedportRebootButton(hass, coordinator),
        SpeedportWPSButton(hass, coordinator),
    ]
    if coordinator.mesh_available:
        buttons.append(SpeedportMeshRebootButton(hass, coordinator))
    async_add_entities(buttons)


class SpeedportReconnectButton(ButtonEntity, SpeedportEntity):
    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, hass: HomeAssistant, speedport: Speedport) -> None:
        """Initialize the button entity."""
        super().__init__(hass, speedport)
        self._attr_name = "Reconnect"
        self._speedport = speedport
        self._attr_unique_id = "speedport_reconnect"

    async def async_press(self) -> None:
        """Send out a restart command."""
        await self._speedport.reconnect()


class SpeedportRebootButton(ButtonEntity, SpeedportEntity):
    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, hass: HomeAssistant, speedport: Speedport) -> None:
        """Initialize the button entity."""
        super().__init__(hass, speedport)
        self._attr_name = "Reboot"
        self._speedport = speedport
        self._attr_unique_id = "speedport_reboot"

    async def async_press(self) -> None:
        """Send out a restart command."""
        await self._speedport.reboot()


class SpeedportMeshRebootButton(ButtonEntity, SpeedportEntity):
    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, hass: HomeAssistant, speedport: Speedport) -> None:
        """Initialize the button entity."""
        super().__init__(hass, speedport)
        self._attr_name = "Reboot mesh"
        self._speedport = speedport
        self._attr_unique_id = "speedport_mesh_reboot"

    async def async_press(self) -> None:
        """Restart the mesh repeaters, not the router."""
        await self._speedport.reboot_mesh()


class SpeedportWPSButton(ButtonEntity, SpeedportEntity):
    _attr_device_class = ButtonDeviceClass.IDENTIFY

    def __init__(self, hass: HomeAssistant, speedport: Speedport) -> None:
        """Initialize the button entity."""
        super().__init__(hass, speedport)
        self._attr_name = "WPS on"
        self._speedport: Speedport = speedport
        self._attr_unique_id = "speedport_wps"

    async def async_press(self) -> None:
        """Send out a restart command."""
        await self._speedport.wps_on()
