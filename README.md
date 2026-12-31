<img src="custom_components/tplink_sg/brand/icon.png" width="96" alt="">

# TP-Link Easy Smart VLAN für Home Assistant

Überwacht den Switch und ändert seine VLANs direkt aus Home Assistant. Alles läuft lokal über die Weboberfläche des Switches.

Entwickelt für TL-SG108PE 5.0 mit Firmware 1.0.1 Build 20260330. Andere Modelle können abweichen.

## Funktionen

- Verbindung und Geschwindigkeit je Port
- Paketzähler je Port
- Ungetaggtes VLAN je Port per Auswahlliste
- Aktionen: Port-VLANs setzen (auch getaggte), VLAN anlegen, VLAN löschen

## Installation

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=behrensmarius&repository=ha-tplink-sg&category=integration)

1. Auf den Button klicken, die eigene Home-Assistant-Adresse bestätigen und die Integration in HACS herunterladen. Ohne Button: `https://github.com/behrensmarius/ha-tplink-sg` in HACS als benutzerdefiniertes Repository vom Typ Integration hinzufügen.
2. Home Assistant neu starten.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach „TP-Link Easy Smart VLAN“ suchen, Adresse und Anmeldung des Switches eintragen.

## VLANs ändern

Die Auswahlliste **Port n VLAN** ändert nur das ungetaggte VLAN, getaggte bleiben erhalten. Für getaggte VLANs gibt es die Aktion `tplink_sg.set_port_vlan`:

```yaml
action: tplink_sg.set_port_vlan
data:
  device_id: DEINE_GERAETE_ID
  port: 3
  untagged_vlan: 10
  tagged_vlans: [20, 30]
```

Nach jeder Änderung liest die Integration den Switch neu aus und meldet einen Fehler, wenn er sie nicht übernommen hat.

> **Achtung:** Es gibt keine Sperre für Ports in Benutzung. Änderst du den Port, über den Home Assistant den Switch erreicht, kannst du dich aussperren.

Der Switch speichert Änderungen sofort dauerhaft.

## Hinweise

- Der Switch zählt nur Pakete, keine Bytes. Deshalb gibt es keine Datenraten.
- PoE-Werte zeigt dieses Modell in seiner Oberfläche nicht an.
- VLANs funktionieren nur, wenn 802.1Q-VLAN auf dem Switch eingeschaltet ist.
- Ein VLAN braucht immer mindestens einen Port. Beim Anlegen muss deshalb ein getaggter Port angegeben werden, und das Löschen entfernt das VLAN auch von getaggten Ports.
- VLAN-Namen dürfen nur Buchstaben und Ziffern enthalten, höchstens 10 Zeichen.
- Die Anmeldung läuft wie im Browser unverschlüsselt über HTTP. Der Switch gehört deshalb in ein vertrauenswürdiges Netz.
- Kein offizielles Produkt des Herstellers.

## Tests

`pip install pytest-homeassistant-custom-component`, danach `pytest`. Die Tests laufen gegen einen nachgebildeten Switch.
