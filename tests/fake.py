"""Simulated switch with the page layout of a TL-SG108PE."""

from aiohttp import web

USER, PASSWORD = "admin", "geheim"


class FakeSwitch:
    """State and pages."""

    UNIQUE_ID = "02:00:00:00:00:02"

    def __init__(self):
        self.password = PASSWORD
        self.sessions = set()
        self.broken = self.ignore_writes = False
        self.enabled = 1
        self.vlans = {1: "Default", 10: "mgmt", 20: "iot", 30: "guest"}
        # 0 untagged, 1 tagged, 2 no member
        self.roles = {
            1: [0, 2, 2, 1],
            10: [2, 0, 2, 2],  # only one port
            20: [2, 1, 0, 2],
            30: [2, 1, 2, 0],
        }
        self.pvid = [1, 10, 20, 30]

    def assignment(self):
        result = {}
        for port in range(1, 5):
            untagged = [v for v, r in self.roles.items() if r[port - 1] == 0]
            assert untagged == [self.pvid[port - 1]]
            result[port] = (
                untagged[0],
                {v for v, r in self.roles.items() if r[port - 1] == 1},
            )
        return result

    def app(self):
        app = web.Application()
        app.router.add_route("*", "/{page}", self.handle)
        return app

    async def handle(self, request):
        if self.broken:
            return web.Response(status=500)
        page, form = request.match_info["page"], await request.post()
        html = lambda text: web.Response(text=text, content_type="text/html")
        login = "<script>\nvar logonInfo = new Array(\n{},\n0,0);\nvar g_year=2026;\n</script>"
        if page == "logon.cgi":
            if (form["username"], form["password"]) != (USER, self.password):
                return html(login.format(1))
            answer = html(login.format(0))
            session = f"s{len(self.sessions)}"
            self.sessions.add(session)
            answer.set_cookie("H_P_SSID", session)
            return answer
        if request.cookies.get("H_P_SSID") not in self.sessions:
            return html(login.format(0))
        if page.endswith(".cgi"):
            if not self.ignore_writes:
                self.write(page, request.query)
            return html("<script>location.href='Vlan8021QRpm.htm'</script>")
        return html(f"<script>\n{getattr(self, 'p_' + page.split('.')[0])()}\n</script>")

    def write(self, page, query):
        if page == "vlanPvidSet.cgi":
            for index in range(4):
                if int(query["pbm"]) >> index & 1:
                    self.pvid[index] = int(query["pvid"])
        elif "qvlan_add" in query:
            vlan = int(query["vid"])
            if all(query[f"selType_{n}"] == "2" for n in range(1, 5)):
                return
            self.vlans[vlan] = query["vname"]
            self.roles[vlan] = [int(query[f"selType_{n}"]) for n in range(1, 5)]
        else:
            del self.vlans[int(query["selVlans"])], self.roles[int(query["selVlans"])]

    def p_SystemInfoRpm(self):
        return f"""var info_ds = {{
descriStr:[
"switch2"
],
macStr:[
"{self.UNIQUE_ID.upper()}"
],
firmwareStr:[
"1.0.1 Build 20260330 Rel.42395"
],
hardwareStr:[
"TL-SG108PE 5.0"
]
}};
var tip = "";"""

    def p_PortSettingRpm(self):
        return """var max_port_num = 4;
var all_info = {
state:[1,1,0,1,0,0],
trunk_info:[0,0,0,0,0,0],
spd_cfg:[1,1,1,1,0,0],
spd_act:[6,2,0,5,0,0],
fc_cfg:[0,0,0,0,0,0],
fc_act:[0,0,0,0,0,0]
};"""

    def p_PortStatisticsRpm(self):
        return """var max_port_num = 4;
var all_info = {
state:[1,1,0,1,0,0],
link_status:[6,2,0,5,0,0],
pkts:[11,0,12,0,21,0,22,0,0,0,0,0,41,0,42,0,0,0]
};"""

    def p_Vlan8021QRpm(self):
        masks = lambda role: ",".join(
            hex(sum(1 << i for i, x in enumerate(r) if x == role))
            for r in self.roles.values()
        )
        return f"""var qvlan_ds = {{
state:{self.enabled},
portNum:4,
vids:[{",".join(map(str, self.vlans))}],
count:{len(self.vlans)},
maxVids:32,
names:[{",".join(f"'{n}'" for n in self.vlans.values())}],
tagMbrs:[{masks(1)}],
untagMbrs:[{masks(0)}],
lagIds:[0,0,0,0],
lagMbrs:[]
}};"""

    def p_Vlan8021QPvidRpm(self):
        return f"var pvid_ds = {{\nstate:{self.enabled},\nportNum:4,\npvids:[{','.join(map(str, self.pvid))}]\n}};"
