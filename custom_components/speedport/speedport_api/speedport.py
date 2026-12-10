import logging
from datetime import datetime, timedelta

import aiohttp

from . import exceptions
from .api import SpeedportApi
from .device import WlanDevice

_LOGGER = logging.getLogger(__name__)

# A router that delivered IP data and then answers 404 (e.g. while it restarts)
# is asked again this rarely.
IP_DATA_RETRY = timedelta(hours=1)
# Polling runs every few seconds; the last mesh restart changes rarely and each
# read costs the router a page and a data request.
MESH_REFRESH = timedelta(minutes=10)
# The web UI waits this long after a mesh restart before it reads the date (#24).
MESH_RESTART_TIME = timedelta(minutes=2)


class Speedport:
    def __init__(
        self,
        host: str,
        password: str,
        https: bool,
        session: aiohttp.ClientSession,
        pause_time: int = 5,
    ):
        self._api = SpeedportApi(host, password, https, session, pause_time)
        self._status = {}
        self._ip_data = {}
        self._ip_data_retry_at: datetime | None = None
        self._ip_data_missing = False
        self._mesh = {}
        self._mesh_refresh_at: datetime | None = None
        self._mesh_missing = False

    def __getitem__(self, item):
        if (status := self._status.get(item)) is not None:
            return status
        if (ip_data := self._ip_data.get(item)) is not None:
            return ip_data
        if (mesh := self._mesh.get(item)) is not None:
            return mesh
        raise KeyError

    def get(self, item, default=None):
        try:
            return self[item]
        except KeyError:
            return default

    async def create(self):
        await self.update_status()
        return self

    def set_pause_time(self, pause_time: int):
        self._api.pause_time = pause_time

    @property
    def api(self) -> SpeedportApi:
        return self._api

    @property
    async def devices(self) -> dict[str, WlanDevice]:
        data = await self.api.get_devices()
        devices = data.get("addmlandevice", []) + data.get("addmwlan5device", [])
        devices += data.get("addmwlandevice", []) + data.get("addmdevice", [])
        devices = sorted(devices, key=lambda d: int(d["mdevice_ipv4"].split(".")[-1]))
        return {device.get("mdevice_mac"): WlanDevice(device) for device in devices}

    async def wifi_on(self):
        await self.api.set_wifi(status=True, guest=False)

    async def wifi_off(self):
        await self.api.set_wifi(status=False, guest=False)

    async def wps_on(self):
        await self.api.wps_on()

    async def reconnect(self):
        await self.api.reconnect()

    async def reboot(self):
        await self.api.reboot()

    async def reboot_mesh(self):
        await self.api.reboot_mesh()
        self._mesh_refresh_at = datetime.now() + MESH_RESTART_TIME

    @property
    def mesh_available(self) -> bool:
        """False once the router answered that it has no mesh page (HTTP 404)."""
        return not self._mesh_missing

    async def update_mesh_status(self):
        """Raises LoginPausedError while the session is lost; data stays as it was."""
        if self._mesh_missing or (
            self._mesh_refresh_at and datetime.now() < self._mesh_refresh_at
        ):
            return
        self._mesh_refresh_at = datetime.now() + MESH_REFRESH
        try:
            self._mesh = await self.api.get_mesh_status()
        except exceptions.NotAvailableError as exc:
            if not self._mesh:
                _LOGGER.info("No mesh, not asked again until reload: %s", exc)
                self._mesh_missing = True
            return
        # Field names besides reboot_date are not known yet, e.g. the mesh
        # device count the web UI uses (#24).
        _LOGGER.debug("Mesh status: %s", self._mesh)

    async def wifi_guest_on(self):
        await self.api.set_wifi(status=True, guest=True)

    async def wifi_guest_off(self):
        await self.api.set_wifi(status=False, guest=True)

    async def wifi_office_on(self):
        await self.api.set_wifi(status=True, office=True)

    async def wifi_office_off(self):
        await self.api.set_wifi(status=False, office=True)

    async def update_ip_data(self):
        """Raises LoginPausedError while the session is lost; data stays as it was."""
        if self._ip_data_missing or (
            self._ip_data_retry_at and datetime.now() < self._ip_data_retry_at
        ):
            return
        try:
            self._ip_data = await self.api.get_ip_data()
        except exceptions.NotAvailableError as exc:
            if not self._ip_data:
                # Never delivered since the start: this model has none (Speedport
                # Smart 3, #19). Each further try needs a login once the router
                # has dropped the idle session.
                _LOGGER.info("No IP data, not asked again until reload: %s", exc)
                self._ip_data_missing = True
                return
            if not self._ip_data_retry_at:
                _LOGGER.info("No IP data: %s", exc)
            self._ip_data_retry_at = datetime.now() + IP_DATA_RETRY
        else:
            self._ip_data_retry_at = None

    async def update_status(self):
        self._status = await self.api.get_status()

    @property
    def device_name(self):
        return self._status.get("device_name", "")

    @property
    def serial_number(self):
        return self._status.get("serial_number", "")

    @property
    def firmware_version(self):
        return self._status.get("firmware_version", "")

    @property
    def dsl_downstream(self):
        return int(self._status.get("dsl_downstream", "0"))

    @property
    def dsl_upstream(self):
        return int(self._status.get("dsl_upstream", "0"))

    @property
    def inet_download(self):
        return int(self._status.get("inet_download", "0"))

    @property
    def inet_upload(self):
        return int(self._status.get("inet_upload", "0"))

    @property
    def inet_uptime(self):
        return datetime.fromisoformat(self._status.get("inet_uptime"))

    @property
    def online_status(self):
        return self._status.get("onlinestatus", "")

    @property
    def login_state(self):
        return bool(self._status.get("loginstate"))

    @property
    def rebooting(self):
        return bool(self._status.get("rebooting"))

    @property
    def wlan_active(self):
        return bool(int(self._status.get("use_wlan")))

    @property
    def wlan_guest_active(self):
        return bool(int(self._status.get("wlan_guest_active")))

    @property
    def wlan_office_active(self):
        return bool(int(self._status.get("wlan_office_active")))

    @property
    def wlan_ssid(self):
        return self._status.get("wlan_ssid")

    @property
    def wlan_guest_ssid(self):
        return self._status.get("wlan_guest_ssid")

    @property
    def wlan_office_ssid(self):
        return self._status.get("wlan_office_ssid")

    @property
    def dns_v4(self):
        return self._ip_data.get("dns_v4", "")

    @property
    def dns_v6(self):
        return self._ip_data.get("dns_v6", "")

    @property
    def gateway_ip_v4(self):
        return self._ip_data.get("gateway_ip_v4", "")

    @property
    def gateway_ip_v6(self):
        return self._ip_data.get("gateway_ip_v6", "")

    @property
    def public_ip_v4(self):
        return self._ip_data.get("public_ip_v4", "")

    @property
    def public_ip_v6(self):
        return self._ip_data.get("public_ip_v6", "")

    @property
    def sec_dns_v4(self):
        return self._ip_data.get("sec_dns_v4", "")

    @property
    def sec_dns_v6(self):
        return self._ip_data.get("sec_dns_v6", "")

    @property
    def transmitted_ip_v6_pool_for_lan(self):
        return self._ip_data.get("transmitted_ip_v6_pool_for_lan", "")

    @property
    def used_ip_v6_lan(self):
        return self._ip_data.get("used_ip_v6_lan", "")

    @property
    async def wps_remaining(self):
        return int((await self.api.get_wps_state())["wlan_wps_state"])

    async def login(self):
        return await self.api.login()
