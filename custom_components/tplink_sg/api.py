"""Client for the web interface of TP-Link Easy Smart switches."""

from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import urlencode

import aiohttp

from .models import Port, SwitchAuthError, SwitchData, SwitchError

_TIMEOUT = aiohttp.ClientTimeout(total=15)
# Value of the switch -> speed in Mbit/s, full duplex
_SPEED = {
    2: (10, False),
    3: (10, True),
    4: (100, False),
    5: (100, True),
    6: (1000, True),
}
_LOGIN_ERRORS = {
    2: "the user is not allowed to log in",
    3: "too many users are logged in",
    4: "too many users are logged in",
    5: "the session has expired",
}
_UNTAGGED, _TAGGED, _NO_MEMBER = 0, 1, 2


class SwitchClient:
    """Reads and changes a switch through its web pages."""

    # The switch stores every change at once.
    NEEDS_SAVE = False
    # It refuses VLANs without any port.
    NEEDS_MEMBER = True

    def __init__(self, host: str, username: str, password: str) -> None:
        """Initialize."""
        self._base = f"http://{host}"
        self._credentials = {
            "username": username,
            "password": password,
            "logon": "Login",
        }
        self._session: aiohttp.ClientSession | None = None
        self._logged_in = False
        self._table: dict[str, Any] = {}
        self.vlan_page: str | None = None
        self.hint = ""

    async def close(self) -> None:
        """Close the connection."""
        if self._session:
            await self._session.close()
            self._session = None
        self._logged_in = False

    async def _raw(self, path: str, data: dict[str, str] | None = None) -> str:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                cookie_jar=aiohttp.CookieJar(unsafe=True, quote_cookie=False),
                timeout=_TIMEOUT,
            )
        try:
            async with self._session.request(
                "GET" if data is None else "POST",
                f"{self._base}/{path}",
                data=data,
                headers={"Referer": f"{self._base}/"},
            ) as response:
                body = await response.read()
                if response.status not in (200, 401):
                    raise SwitchError(f"{path}: HTTP {response.status}")
                return body.decode("utf-8", "replace")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SwitchError(
                f"{path.partition('?')[0]}: {err or type(err).__name__}"
            ) from err

    async def _login(self) -> None:
        self._logged_in = False
        if self._session:
            self._session.cookie_jar.clear()
        code = _login_code(await self._raw("logon.cgi", self._credentials))
        if code == 1:
            raise SwitchAuthError("user name or password is wrong")
        if code != 0:
            raise SwitchError(f"login: {_LOGIN_ERRORS.get(code, code)}")
        self._logged_in = True

    async def _page(self, path: str) -> str:
        """Load a page and log in when needed."""
        if self._logged_in:
            page = await self._raw(path)
            if _login_code(page) is None:
                return page
        await self._login()
        page = await self._raw(path)
        if _login_code(page) is not None:
            raise SwitchError("the session was closed right after the login")
        return page

    async def fetch(self, *, vlans: bool) -> SwitchData:
        """Read the switch."""
        data = parse_info(await self._page("SystemInfoRpm.htm"))
        parse_ports(await self._page("PortSettingRpm.htm"), data)
        parse_statistics(await self._page("PortStatisticsRpm.htm"), data)
        if vlans:
            self.vlan_page = await self._page("Vlan8021QRpm.htm")
            pvids = await self._page("Vlan8021QPvidRpm.htm")
            self._table = parse_vlans(self.vlan_page, pvids, data)
        return data

    async def _write_vlan(
        self, vlan_id: int, name: str, roles: dict[int, int]
    ) -> None:
        """Create a VLAN or replace its members."""
        query = {"vid": vlan_id, "vname": name}
        query |= {f"selType_{number}": role for number, role in roles.items()}
        query["qvlan_add"] = "Add/Modify"
        answer = await self._page(f"qvlanSet.cgi?{urlencode(query)}")
        tip = re.search(r"""var\s+tip\s*=\s*["']([^"']+)["']""", answer)
        self.hint = f" ({tip[1]})" if tip else ""

    async def set_port_vlan(
        self, port: Port, untagged: int, tagged: frozenset[int]
    ) -> None:
        """Change memberships: join first, then PVID, then leave."""
        table = self._table

        async def write(vlan_id: int, role: int) -> None:
            roles = dict(table[vlan_id]["roles"])
            if roles.get(port.number) == role:
                return
            roles[port.number] = role
            await self._write_vlan(vlan_id, table[vlan_id]["name"], roles)

        for vlan_id, entry in table.items():
            others = {r for n, r in entry["roles"].items() if n != port.number}
            if (
                vlan_id not in {untagged, *tagged}
                and entry["roles"][port.number] != _NO_MEMBER
                and others == {_NO_MEMBER}
            ):
                raise SwitchError(
                    f"port {port.number} is the last port of VLAN {vlan_id}; "
                    "add another port or delete the VLAN"
                )
        for vlan_id in table:
            if vlan_id == untagged:
                await write(vlan_id, _UNTAGGED)
            elif vlan_id in tagged:
                await write(vlan_id, _TAGGED)
        await self._page(f"vlanPvidSet.cgi?pbm={1 << (port.number - 1)}&pvid={untagged}")
        for vlan_id in table:
            if vlan_id != untagged and vlan_id not in tagged:
                await write(vlan_id, _NO_MEMBER)

    async def create_vlan(
        self, vlan_id: int, name: str, ports: frozenset[int]
    ) -> None:
        """Create a VLAN with these ports tagged."""
        everyone = next(iter(self._table.values()))["roles"]
        # The switch accepts only letters and digits.
        name = re.sub(r"[^A-Za-z0-9]", "", name)[:10] or f"VLAN{vlan_id}"
        await self._write_vlan(
            vlan_id,
            name,
            {n: _TAGGED if n in ports else _NO_MEMBER for n in everyone},
        )

    async def delete_vlan(self, vlan_id: int) -> None:
        """Delete a VLAN."""
        await self._page(f"qvlanSet.cgi?selVlans={vlan_id}&qvlan_del=Delete")

    async def set_poe(self, number: int, on: bool) -> None:
        """Not offered: the tested model has no PoE settings."""
        raise SwitchError("PoE is not supported")

    async def save(self) -> None:
        """Nothing to do."""


def _login_code(page: str) -> int | None:
    """Return the code of the login page, None for every other page."""
    match = re.search(r"var\s+logonInfo\s*=\s*new Array\(\s*(\d+)", page)
    return int(match[1]) if match else None


def _values(text: str) -> list[int | str]:
    """Split a JavaScript list of numbers and strings."""
    return [
        text_value if number == "" else int(number, 0)
        for text_value, number in re.findall(
            r"""["']([^"']*)["']|(0x[0-9a-fA-F]+|\d+)""", text
        )
    ]


def _object(page: str, name: str) -> dict[str, Any]:
    """Read ``var name = {key:[1,2],other:3}``."""
    match = re.search(rf"var\s+{name}\s*=\s*\{{(.*?)\}}", page, re.S)
    if match is None:
        raise SwitchError(f"page without {name}")
    result: dict[str, Any] = {}
    for key, many, one in re.findall(
        r"""(\w+)\s*:\s*(?:\[(.*?)\]|("[^"]*"|'[^']*'|\w+))""", match[1], re.S
    ):
        result[key] = _values(one)[0] if one and _values(one) else _values(many)
    return result


def parse_info(page: str) -> SwitchData:
    """Parse ``SystemInfoRpm.htm``."""
    info = _object(page, "info_ds")

    def text(key: str) -> str:
        value = info.get(key)
        return str(value[0]) if isinstance(value, list) and value else ""

    mac = text("macStr").replace("-", ":").lower()
    if not mac:
        raise SwitchError("SystemInfoRpm.htm has an unknown layout")
    return SwitchData(
        unique_id=mac,
        mac=mac,
        name=text("descriStr"),
        model=text("hardwareStr") or "Easy Smart",
        firmware=text("firmwareStr") or None,
    )


def _port_count(page: str) -> int:
    match = re.search(r"var\s+max_port_num\s*=\s*(\d+)", page)
    if match is None:
        raise SwitchError("page without number of ports")
    return int(match[1])


def parse_ports(page: str, data: SwitchData) -> None:
    """Parse ``PortSettingRpm.htm``."""
    info = _object(page, "all_info")
    for index in range(_port_count(page)):
        speed, full = _SPEED.get(info["spd_act"][index], (None, None))
        data.ports[index + 1] = Port(
            number=index + 1,
            enabled=info["state"][index] == 1,
            link=info["spd_act"][index] != 0,
            speed=speed,
            full_duplex=full,
        )


def parse_statistics(page: str, data: SwitchData) -> None:
    """Parse ``PortStatisticsRpm.htm``: four counters per port."""
    packets = _object(page, "all_info").get("pkts", [])
    for number, port in data.ports.items():
        if len(values := packets[(number - 1) * 4 : number * 4]) == 4:
            port.tx_packets, port.rx_packets = values[0], values[2]


def parse_vlans(page: str, pvids: str, data: SwitchData) -> dict[int, dict[str, Any]]:
    """Parse ``Vlan8021QRpm.htm`` and ``Vlan8021QPvidRpm.htm``."""
    info = _object(page, "qvlan_ds")
    if not info.get("state"):
        data.vlans = None
        return {}
    table: dict[int, dict[str, Any]] = {}
    for vlan_id, name, tagged, untagged in zip(
        info["vids"], info["names"], info["tagMbrs"], info["untagMbrs"], strict=False
    ):
        table[vlan_id] = {
            "name": str(name),
            "roles": {
                number: _UNTAGGED
                if untagged >> (number - 1) & 1
                else _TAGGED
                if tagged >> (number - 1) & 1
                else _NO_MEMBER
                for number in data.ports
            },
        }
    data.vlans = {vlan_id: entry["name"] for vlan_id, entry in table.items()}
    default = _object(pvids, "pvid_ds")["pvids"]
    for number, port in data.ports.items():
        port.untagged_vlan = default[number - 1]
        port.tagged_vlans = frozenset(
            vlan_id
            for vlan_id, entry in table.items()
            if entry["roles"][number] == _TAGGED
        )
    return table
