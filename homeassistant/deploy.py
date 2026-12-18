"""Thermostat: Home Assistant alert automation + "Thermostat" dashboard. Re-runnable (overwrites both).

This is an example to adapt, not something to run as is. READ README.md IN THIS FOLDER FIRST: it lists what to
set up in HA beforehand, what to edit here, and what this overwrites.

    pip install websocket-client
    HA_HOST=homeassistant.example.com HA_TOKEN=<long-lived access token> python3 deploy.py
"""
import json
import os
import sys
import urllib.request

import websocket

_host = os.environ["HA_HOST"].rstrip("/")   # HTTPS, unless it starts with http://
TLS = "" if _host.startswith("http://") else "s"
HA = _host.split("://")[-1]
TOKEN = os.environ["HA_TOKEN"]
T = "thermostat"
CLIMATE = f"climate.{T}_thermostat"

ROOMS = [  # (entity, name): what the thermostat shows, in °F
    # Rooms are HA template helpers ("Thermostat room <name>") that point at whichever sensor is in use.
    (f"sensor.{T}_temperature_thermostat", "Thermostat"),
    (f"sensor.{T}_room_guest_room", "Guest Room"),
    (f"sensor.{T}_room_living_room", "Living Room"),
    (f"sensor.{T}_room_office", "Office"),
    (f"sensor.{T}_room_bedroom_1", "Bedroom 1"),
    (f"sensor.{T}_room_bedroom_2", "Bedroom 2"),
    (f"sensor.{T}_room_kitchen", "Kitchen"),
    (f"sensor.{T}_room_main_bedroom", "Main Bedroom"),
]
DOORS = "binary_sensor.thermostat_exterior_doors"  # HA group helper: doors that pause the thermostat
OUTSIDE = ("sensor.outdoor_temperature", "Outside")

# --------------------------------------------------------------------------- room sensors
# What each "Thermostat room <name>" helper reads: (sensor, minutes its last report counts, stale flag or "").
# The helper averages the sources that are fresh and read 40-100 °F; none left -> "unknown", and the
# thermostat leaves the room out (and the "room sensor stopped" alert below fires).
#
# Freshness is the whole point: HA keeps a silent sensor's last value forever. Once a bedroom's Zigbee H&T
# dropped off the network, its HA entity froze at 65.4 °F, and the thermostat heated for it all evening (and
# raised "heat isn't working", since that room never warmed).
#
# Zigbee Shelly H&Ts are set to report temperature at least every 60 s (Zigbee2MQTT reporting: min 10 s,
# max 60 s, change 0.1 °C; Zigbee2MQTT's default is hourly / 1 °C), so 15 min means ~15 missed reports.
# BTHome (BLE) Shellys broadcast on their own schedule: 30 min. HomePods also have a "stale" flag.
ZB_MIN, BLE_MIN = 15, 30
ROOM_SOURCES = {   # example entity IDs: replace with your own
    "guest_room": [("sensor.guest_room_h_t_temperature", ZB_MIN, "")],
    # Same Shelly H&T over both radios: Zigbee first, BLE as backup.
    "living_room": [("sensor.living_room_h_t_zigbee_temperature", ZB_MIN, ""),
                    ("sensor.living_room_h_t_ble_temperature", BLE_MIN, "")],
    "office": [("sensor.office_h_t_temperature", ZB_MIN, "")],
    "bedroom_1": [("sensor.bedroom_1_h_t_temperature", ZB_MIN, "")],
    "bedroom_2": [("sensor.bedroom_2_h_t_zigbee_temperature", ZB_MIN, ""),
                  ("sensor.bedroom_2_h_t_ble_temperature", BLE_MIN, "")],
    # A battery device on Zigbee2MQTT's default (hourly) reporting needs 60 min, not ZB_MIN.
    "kitchen": [("sensor.kitchen_temperature", 60, "")],
    # HomePods, with a template binary sensor that says when each has gone stale.
    "main_bedroom": [("sensor.main_bedroom_h_t_temperature", ZB_MIN, ""),
                        ("sensor.main_bedroom_homepod_a_temperature", 60, "binary_sensor.main_bedroom_homepod_a_stale"),
                        ("sensor.main_bedroom_homepod_b_temperature", 60, "binary_sensor.main_bedroom_homepod_b_stale")],
}
ROOM_NAMES = {e.split(f"{T}_room_")[1]: n for e, n in ROOMS if f"{T}_room_" in e}


def room_template(key):
    srcs = ROOM_SOURCES[key]
    listing = "\n   ".join(f"{s} ({m} min{', stale flag ' + f if f else ''})" for s, m, f in srcs)
    return ("{# Managed by thermostat/homeassistant/deploy.py (ROOM_SOURCES) - edits here get overwritten.\n"
            "   Thermostat input for " + ROOM_NAMES[key] + ": the average of these sources that have reported\n"
            "   recently and read 40-100 F, else unknown (the thermostat leaves the room out):\n   " + listing + " #}\n"
            "{% set ns = namespace(v=[]) %}\n"
            "{% for source, max_min, stale in " + json.dumps([list(s) for s in srcs]).replace('"', "'") + " %}\n"
            "  {% set x = states(source) | float(none) %}\n"
            "  {% if x is not none and 40 <= x <= 100 and states[source] is not none\n"
            "        and (now() - states[source].last_reported).total_seconds() < max_min * 60\n"
            "        and not (stale and is_state(stale, 'on')) %}{% set ns.v = ns.v + [x] %}{% endif %}\n"
            "{% endfor %}\n"
            "{{ (ns.v | sum / ns.v | count) | round(2) if ns.v else none }}")


ROOM_STALE_MIN = 10   # a room with no fresh reading this long sends a phone alert

# Any Zigbee (MQTT) or BTHome temperature sensor in HA that stops reporting -> phone alert (to notify_phone's
# default target), whether or not the thermostat uses it. The list is picked up at deploy time, so redeploy after
# adding sensors. Cleared from the HA notifications panel when the sensor reports again.
STUCK_MIN = {"mqtt": max(30, ZB_MIN + 30), "bthome": 60}
# ThirdReality soil sensors (the plants) report about hourly on Zigbee2MQTT's default reporting, so 45 min paged
# for healthy sensors several times a day.
# Sinopé floor-heat thermostats report local temperature on a 0.1 °C change or at least hourly (Zigbee2MQTT's
# configure), so a steady floor at night goes ~60 min between reports; 45 min paged for a healthy floor.
STUCK_MIN_BY_MAKER = {"Third Reality": 120, "Sinopé": 90}
STUCK_IGNORE = {}   # entity_id: reason
STUCK_IGNORE_PREFIX = ()   # entity_id prefixes to skip
# One alert per physical sensor, not per entity. Every Shelly BLU H&T ZB here shows up twice, as a Zigbee2MQTT
# entity and a BTHome (BLE) entity, and it only counts as stuck when ALL its copies are silent. Per entity, each
# BLE dropout paged even while the same sensor was reporting fine over Zigbee: nearly every alert was
# a BLE gap, with zero Zigbee gaps for the same sensors. The two copies are matched by hardware address: the Zigbee IEEE is the BLE MAC with
# ff:fe in the middle (EUI-64).
# A room whose real sources (ignoring HomePods with a stale flag) are all one physical sensor is covered by
# "Room sensor stopped", which fires sooner; alerting on it here too would just send the same news twice.
STUCK_DISCOVER = ("{% for p in ['mqtt', 'bthome'] %}{% for e in integration_entities(p) | select('match', 'sensor\\.') %}"
                  "{% if is_state_attr(e, 'device_class', 'temperature') %}{% set d = device_id(e) %}"
                  "{{ p }} {{ e }} {{ ((device_attr(d, 'connections') or []) | list | map('last') | list"
                  " + (device_attr(d, 'identifiers') or []) | list | map('last') | list) | join(',') or e }}"
                  " {{ device_attr(d, 'manufacturer') or '' }}\n{% endif %}"
                  "{% endfor %}{% endfor %}")


def hw_key(ids):
    """The physical sensor behind an entity: its Zigbee IEEE (BLE MACs mapped to their EUI-64), else ids as is."""
    for i in ids.split(","):
        if i.startswith("zigbee2mqtt_0x"):
            return i[len("zigbee2mqtt_0x"):].lower()
        parts = i.split(":")
        if len(parts) == 6 and all(len(x) == 2 for x in parts):
            m = "".join(parts).lower()
            return m[:6] + "fffe" + m[6:]
    return ids


def stuck_automation(groups):   # groups: [[(platform, entity_id, minutes), ...]], Zigbee copy first
    def age(e, op, mins):
        return ("(states['" + e + "'] is not none and (now() - states['" + e + "'].last_reported)"
                ".total_seconds() " + op + " " + str(mins * 60) + ")")
    triggers, choose = [], []
    for i, group in enumerate(groups):
        _p, e, mins = group[0]
        both = len(group) > 1
        how = ", ".join(f"{x} ({p}, {m} min)" for p, x, m in group)
        last = ("[" + ", ".join("states['" + x + "'].last_reported" for _p, x, _m in group) + "] | max")
        triggers += [{"trigger": "template", "id": f"stuck_{i}", "value_template":
                      "{{ " + " and ".join(age(x, ">", m) for _p, x, m in group) + " }}"},
                     {"trigger": "template", "id": f"ok_{i}", "value_template":
                      "{{ " + " or ".join(age(x, "<", m) for _p, x, m in group) + " }}"}]
        tag = "temp_sensor_stuck_" + e.split(".", 1)[1]
        choose += [
            {"conditions": [{"condition": "trigger", "id": f"stuck_{i}"}],
             "sequence": [{"action": "script.notify_phone", "data": {
                 "title": "Temperature sensor stuck",
                 "message": "{{ state_attr('" + e + "', 'friendly_name') or '" + e + "' }} hasn't reported for "
                            + str(mins) + " min" + (" on Zigbee or Bluetooth" if both else "")
                            + " (last: {{ states('" + e + "') }}).",
                 "detail": how + ". Last report "
                           "{{ (" + last + " | as_local).strftime('%a %-I:%M %p') }}. "
                           "Check its battery and Zigbee/BLE connection (a button press makes a Shelly H&T "
                           "report and rejoin). Thermostat rooms that use it drop out on their own.",
                 "tag": tag}}]},
            {"conditions": [{"condition": "trigger", "id": f"ok_{i}"}],
             "sequence": clear_alert(tag)},
        ]
    return {"id": "temperature_sensor_stuck", "alias": "Temperature sensor stuck",
            "description": "Phone alert when a Zigbee/BTHome temperature sensor stops reporting (a sensor seen over "
                           "both radios: only when both are silent). Managed by "
                           "thermostat/homeassistant/deploy.py - edits here get overwritten.",
            "mode": "queued", "max": 50, "triggers": triggers, "actions": [{"choose": choose}]}

# --------------------------------------------------------------------------- alerts
ALERT_PHONE = "mobile_app_phone_1"   # notify_phone's default target


def clear_alert(tag):
    """Actions that withdraw a notify_phone alert: the HA notifications panel entry and the phone notification."""
    return [{"action": "persistent_notification.dismiss", "data": {"notification_id": tag}},
            {"action": f"notify.{ALERT_PHONE}", "continue_on_error": True,
             "data": {"message": "clear_notification", "data": {"tag": tag}}}]


ALERTS = [  # trigger id, entity, title, message, detail
    ("heat_fault", f"binary_sensor.{T}_heat_not_working", "Heat isn't working",
     "The furnace has been called for a while but the house isn't warming.",
     "W1 has been on for the 'Fault after' time with no 0.5 °F rise in the room being heated. "
     "If air is blowing warm, check that room's sensor is updating. Otherwise check the furnace (power "
     "switch, error code on its board, filter, gas)."),
    ("cool_fault", f"binary_sensor.{T}_cooling_not_working", "AC isn't cooling",
     "Cooling has run for a while but the house isn't cooling.",
     "Y1 has been on for the 'Fault after' time with no 0.5 °F drop. Check the outdoor unit, its "
     "breaker/disconnect, and the filter."),
    ("freeze", f"binary_sensor.{T}_freeze_protection_active", "Freeze protection on",
     "A room dropped below the freeze limit; the thermostat is heating regardless of mode.",
     "Freeze protection forces W1 on in any mode (Off included) until the coldest room is 2 °F above "
     "the limit."),
    ("power", f"binary_sensor.{T}_24_vac_lost", "Furnace power lost",
     "The thermostat lost 24 VAC from the furnace. Heating and cooling can't run.",
     "The base board no longer sees the furnace transformer. Check the furnace switch/breaker and the "
     "furnace door safety switch. The panel is running on its battery or USB."),
    ("filter", f"binary_sensor.{T}_filter_due", "Replace the furnace filter",
     "The blower has run past the filter interval.",
     "Replace the filter, then press 'Filter replaced' (HA) or Settings > Replaced (hold) on the panel."),
]

# Door left open: the thermostat pauses, so warn if the house average drifts more than DOOR_DRIFT_F past
# the requested range (heat-to in Heat, cool-to in Cool, both in Auto; nothing in Off) while a door is open.
DOOR_DRIFT_F = 3
DOOR_PHONES = ["mobile_app_phone_1", "mobile_app_phone_2"]
_ROOM_HELPERS = [e for e, _n in ROOMS if f"{T}_room_" in e]
DOOR_VARS = (
    "{% set ns = namespace(v=[]) %}"
    "{% for e in " + json.dumps(_ROOM_HELPERS) + " %}{% set x = states(e) | float(none) %}"
    "{% if x is not none %}{% set ns.v = ns.v + [x] %}{% endif %}{% endfor %}"
    "{% set avg = (ns.v | sum / ns.v | count) if ns.v else none %}"
    "{% set m = states('" + CLIMATE + "') %}"
    "{% set lo = state_attr('" + CLIMATE + "', 'target_temp_low') if m == 'heat_cool' "
    "else (state_attr('" + CLIMATE + "', 'temperature') if m == 'heat' else none) %}"
    "{% set hi = state_attr('" + CLIMATE + "', 'target_temp_high') if m == 'heat_cool' "
    "else (state_attr('" + CLIMATE + "', 'temperature') if m == 'cool' else none) %}"
    "{% set cold = avg is not none and lo is not none and avg < lo | float - " + str(DOOR_DRIFT_F) + " %}"
    "{% set hot = avg is not none and hi is not none and avg > hi | float + " + str(DOOR_DRIFT_F) + " %}"
)
DOOR_TRIGGER = DOOR_VARS + "{{ is_state('" + DOORS + "', 'on') and (cold or hot) }}"
DOOR_MESSAGE = (
    DOOR_VARS
    + "{% set open = expand('" + DOORS + "') | selectattr('state', 'eq', 'on') | map(attribute='name') | map('replace', ' Door Door', ' Door') | list %}"
    "{{ open | join(', ') if open else 'A door' }} {{ 'is' if open | count < 2 else 'are' }} open and the house "
    "averages {{ avg | round(1) }}°, {{ 'below heat-to ' ~ lo | round(0) | int if cold else 'above cool-to ' ~ "
    "hi | round(0) | int }}°. Heating and cooling pause while a door is open."
)

# Control room changed (stray presses on the panel once left it on the warm
# office, so the furnace sat idle all night). Alert on any change away from All rooms; clear on the way back.
CONTROL_ROOM = f"select.{T}_control_room"
_ROOM_ENT = json.dumps({n: e for e, n in ROOMS})
CONTROL_MESSAGE = (
    "{% set r = trigger.to_state.state %}{% set e = (" + _ROOM_ENT + ").get(r) %}"
    "The thermostat now heats and cools to {{ r }} only"
    "{% if e and states(e) | is_number %} ({{ states(e) | float | round(1) }}°){% endif %}, not All rooms. "
    "Changed {{ 'on the panel' if trigger.to_state.context.user_id is none else 'in HA' }} "
    "(it was {{ trigger.from_state.state }})."
)
# Catch-all: a room that All rooms holds sitting well below heat-to while the furnace is idle, for any reason.
COLD_F, COLD_MIN = 5, 45
_HELD = [(e, f"switch.{T}_all_rooms_{e.split(f'sensor.{T}_room_')[1]}" if f"{T}_room_" in e
          else f"switch.{T}_all_rooms_thermostat", n) for e, n in ROOMS]
COLD_VARS = (
    "{% set m = states('" + CLIMATE + "') %}"
    "{% set lo = state_attr('" + CLIMATE + "', 'target_temp_low') if m == 'heat_cool' "
    "else (state_attr('" + CLIMATE + "', 'temperature') if m == 'heat' else none) %}"
    "{% set ns = namespace(cold=[]) %}"
    "{% if lo is not none %}{% for e, sw, n in " + json.dumps(_HELD) + " %}"
    "{% if is_state(sw, 'on') and states(e) | is_number and states(e) | float < lo | float - " + str(COLD_F) + " %}"
    "{% set ns.cold = ns.cold + [n ~ ' ' ~ states(e) | float | round(1) ~ '°'] %}{% endif %}{% endfor %}{% endif %}"
)
COLD_TRIGGER = (COLD_VARS + "{{ ns.cold | count > 0 and state_attr('" + CLIMATE + "', 'hvac_action') != 'heating' "
                "and not is_state('" + DOORS + "', 'on') }}")
COLD_MESSAGE = (COLD_VARS + "{{ ns.cold | join(', ') }} {{ 'is' if ns.cold | count < 2 else 'are' }} more than "
                + str(COLD_F) + " °F below heat-to ({{ lo | round(0) | int }}°) and the furnace isn't running. "
                "Control room: {{ states('" + CONTROL_ROOM + "') }}.")

automation = {
    "id": "thermostat_alerts",
    "alias": "Thermostat alerts",
    "description": "Phone alerts from the custom thermostat (firmware/esphome/common/protect.yaml): heat or "
                   "cooling not working, freeze protection, lost 24 VAC, filter due, thermostat offline, control room "
                   "changed, rooms left cold. "
                   "Managed by thermostat/homeassistant/deploy.py - edits here get overwritten.",
    "mode": "queued",
    "triggers": [{"trigger": "state", "entity_id": e, "from": "off", "to": "on", "id": tid}
                 for tid, e, *_ in ALERTS]
                + [{"trigger": "state", "entity_id": CLIMATE, "to": "unavailable", "for": {"minutes": 10},
                    "id": "offline"},
                   {"trigger": "template", "value_template": DOOR_TRIGGER, "for": {"minutes": 5},
                    "id": "door_drift"},
                   {"trigger": "state", "entity_id": CONTROL_ROOM, "not_from": ["unknown", "unavailable"],
                    "not_to": ["unknown", "unavailable"], "id": "control_room"},
                   {"trigger": "template", "value_template": COLD_TRIGGER, "for": {"minutes": COLD_MIN},
                    "id": "rooms_cold"}]
                + [{"trigger": "state", "entity_id": f"sensor.{T}_room_{k}", "to": ["unknown", "unavailable"],
                    "for": {"minutes": ROOM_STALE_MIN}, "id": f"room_stale_{k}"} for k in ROOM_SOURCES]
                + [{"trigger": "state", "entity_id": f"sensor.{T}_room_{k}", "from": ["unknown", "unavailable"],
                    "id": f"room_ok_{k}"} for k in ROOM_SOURCES],
    "actions": [{
        "choose": [{"conditions": [{"condition": "trigger", "id": tid}],
                    "sequence": [{"action": "script.notify_phone",
                                  "data": {"title": title, "message": msg, "detail": detail,
                                           "tag": f"thermostat_{tid}"}}]}
                   for tid, _e, title, msg, detail in ALERTS]
        + [{"conditions": [{"condition": "trigger", "id": "offline"}],
            "sequence": [{"action": "script.notify_phone",
                          "data": {"title": "Thermostat offline",
                                   "message": "HA hasn't heard from the thermostat for 10 minutes.",
                                   "detail": "It keeps controlling the house on its own (saved setpoints, its "
                                             "own sensor). Check its Wi-Fi or power.",
                                   "tag": "thermostat_offline"}}]},
           {"conditions": [{"condition": "trigger", "id": "door_drift"}],
            "sequence": [{"variables": {"msg": DOOR_MESSAGE}}]
            + [{"action": "script.notify_phone",
                "data": {"title": "Door open - house drifting", "message": "{{ msg }}",
                         "detail": f"The thermostat pauses while an exterior door is open, and the house average "
                                   f"is now more than {DOOR_DRIFT_F} °F outside the set range. Close the door, or "
                                   f"turn off 'Pause when a door is open'.",
                         "tag": "thermostat_door_drift", "target": phone}} for phone in DOOR_PHONES]}]
        + [{"conditions": [{"condition": "trigger", "id": "control_room"},
                           {"condition": "template", "value_template": "{{ trigger.to_state.state == 'All rooms' }}"}],
            "sequence": clear_alert("thermostat_control_room")},
           {"conditions": [{"condition": "trigger", "id": "control_room"}],
            "sequence": [{"action": "script.notify_phone",
                          "data": {"title": "Thermostat control room changed", "message": CONTROL_MESSAGE,
                                   "detail": "If this wasn't meant, tap All rooms on the panel or set 'Control "
                                             "room' back to All rooms in HA.",
                                   "tag": "thermostat_control_room"}}]},
           {"conditions": [{"condition": "trigger", "id": "rooms_cold"}],
            "sequence": [{"variables": {"msg": COLD_MESSAGE}},
                         {"action": "script.notify_phone",
                          "data": {"title": "Rooms getting cold", "message": "{{ msg }}",
                                   "detail": "Check the control room (should usually be All rooms), the mode, and "
                                             "whether the furnace is answering a heat call.",
                                   "tag": "thermostat_rooms_cold"}}]}]
        + [{"conditions": [{"condition": "trigger", "id": f"room_stale_{k}"}],
            "sequence": [{"action": "script.notify_phone", "data": {
                "title": f"Room sensor stopped: {ROOM_NAMES[k]}",
                "message": f"No recent reading from {ROOM_NAMES[k]} for {ROOM_STALE_MIN} min; the thermostat is "
                           "leaving it out.",
                "detail": "Last reports: " + "; ".join(
                    f"{src} {{{{ (states['{src}'].last_reported | as_local).strftime('%-I:%M %p') "
                    f"if states['{src}'] is not none else 'never' }}}}" for src, _m, _f in ROOM_SOURCES[k])
                    + ". Check the sensor's battery / Zigbee connection (a button press makes a Shelly H&T report "
                      "and rejoin). If it was replaced or moved, update ROOM_SOURCES in "
                      "thermostat/homeassistant/deploy.py.",
                "tag": f"thermostat_room_stale_{k}"}}]} for k in ROOM_SOURCES]
        + [{"conditions": [{"condition": "trigger", "id": f"room_ok_{k}"},
                           {"condition": "template",
                            "value_template": "{{ trigger.to_state.state not in ['unknown', 'unavailable'] }}"}],
            "sequence": clear_alert(f"thermostat_room_stale_{k}")} for k in ROOM_SOURCES],
    }],
}

# --------------------------------------------------------------------------- kitchen floor heat
# The kitchen's electric floor heat (~450 W) is a comfort floor, not a heat source for the open
# kitchen/dining/living space: the tile is over an open-air crawl space. Keep it warm when people are in
# the kitchen and set it back otherwise. Starts ~30 min early because the slab warms slowly.
# The floor thermostat's own sensor is also why the Kitchen is out of "All rooms".
FLOOR = "climate.kitchen_floor"   # "" = no floor heat schedule
FLOOR_WARM, FLOOR_SETBACK = 70, 60  # °F
FLOOR_WARM_PERIODS = [("06:00", "09:00"), ("17:00", "21:00")]  # local time, every day
_floor_warm_now = " or ".join(f"('{a}' <= now().strftime('%H:%M') < '{b}')" for a, b in FLOOR_WARM_PERIODS)
floor_automation = {
    "id": "kitchen_floor_schedule",
    "alias": "Kitchen floor heat schedule",
    "description": "Warm floor mornings and evenings, setback otherwise (managed by thermostat deploy.py).",
    "mode": "single",
    "triggers": [{"trigger": "time", "at": f"{t}:00"} for p in FLOOR_WARM_PERIODS for t in p]
    + [{"trigger": "homeassistant", "event": "start"}],
    "actions": [
        {"variables": {"want": "{{ %d if (%s) else %d }}" % (FLOOR_WARM, _floor_warm_now, FLOOR_SETBACK)}},
        {"if": [{"condition": "template",
                 "value_template": f"{{{{ state_attr('{FLOOR}', 'temperature') | float(0) != want }}}}"}],
         "then": [{"action": "climate.set_temperature", "target": {"entity_id": FLOOR},
                   "data": {"temperature": "{{ want }}"}}]},
    ],
}
# --------------------------------------------------------------------------- end kitchen floor heat

# --------------------------------------------------------------------------- ceiling fans
# The ceiling fans (433 MHz, behind a separate RF fan controller) help move air. Each minute, "Thermostat fans" works out what
# every fan should be doing (off / low / medium, forward / reverse) from the rooms and the thermostat, and
# sends a command only when the fan differs. Speed codes are absolute; off and direction are toggles, so
# direction is only changed with the fan running (the controller sends speed first).
#
# Bedroom fans: comfort, forward (downdraft breeze). Run when the room is warm (cool-to minus 1 °F, or above
#   the middle of the range while cooling), medium at cool-to; off within 1 °F of heat-to. A breeze covers for
#   AC when only a little cooling is needed.
# Stairs fan: evens out the upper and main floors when they differ by 2 °F or more (medium at 4 °F) and the
#   blower runs (heat, cool, mixing, or fan On), or the difference is pushing a room to the edge of the range.
#   Heating season: forward (down) when upstairs is warmer, reverse (up) when it's cooler; cooling season the
#   other way round. The basement isn't connected to the stairwell, so it isn't counted.
# Hands off: a change made by anyone else (remote, HA UI, voice) holds that fan for 4 hours, or until "Night
#   ends" if made during the night window. Fans are commanded at most every 2 minutes and run at least 10.
FAN_MASTER = "Thermostat: use ceiling fans"
FAN_MASTER_ID = "input_boolean.thermostat_use_ceiling_fans"
FANS = [  # key, name, fan entity, room helper (None = stairs). Empty list = no ceiling fans
    ("bedroom_2", "Bedroom 2", "fan.bedroom_2_ceiling_fan_fan", f"sensor.{T}_room_bedroom_2"),
    ("main_bedroom", "Main Bedroom", "fan.main_bedroom_ceiling_fan_fan", f"sensor.{T}_room_main_bedroom"),
    ("stairs", "Stairs", "fan.stairs_ceiling_fan_fan", None),
]
UPSTAIRS = [f"sensor.{T}_room_bedroom_1", f"sensor.{T}_room_bedroom_2", f"sensor.{T}_room_main_bedroom"]
MAIN_FLOOR = [f"sensor.{T}_temperature_thermostat", f"sensor.{T}_room_living_room", f"sensor.{T}_room_kitchen"]
NIGHT_START, NIGHT_END = f"time.{T}_night_starts", f"time.{T}_night_ends"
HOLD_HOURS = 4
PCT = {1: 33, 2: 66}  # low, medium (high is never used)
CMD_GAP_S, MIN_RUN_S, OWN_CHANGE_S = 120, 600, 30
# The fan controller's "state is wrong (flip without sending)" buttons fix HA's copy of a fan's state; those
# fixes aren't someone changing the fan, so they don't start a hold.
FAN_FIX_BUTTONS = {key: [f"button.{key}_ceiling_fan_state_is_wrong",
                         f"button.{key}_ceiling_fan_direction_is_wrong",
                         f"button.{key}_ceiling_fan_resync"] for key, *_ in FANS}


def fan_helpers(key):  # entity ids of a fan's helpers (created in deploy below)
    return f"input_datetime.thermostat_fan_hold_{key}", f"input_datetime.thermostat_fan_command_{key}"


def _floor_list(ents):
    return ("{% set ns = namespace(v=[]) %}{% for e in " + json.dumps(ents) + " %}"
            "{% set x = states(e) | float(none) %}{% if x is not none %}{% set ns.v = ns.v + [x] %}{% endif %}"
            "{% endfor %}{{ ns.v }}")


def _cur(fan):  # current state of a fan, as Jinja sets: on, cl (speed level 0-2-3)
    return ("{% set on = is_state('" + fan + "', 'on') %}"
            "{% set cl = ((state_attr('" + fan + "', 'percentage') | float(0)) * 3 / 100) | round(0) | int "
            "if on else 0 %}")


fan_common = {
    "mode": "{{ states('" + CLIMATE + "') }}",
    "act": "{{ state_attr('" + CLIMATE + "', 'hvac_action') }}",
    "lo": "{% set l = state_attr('" + CLIMATE + "', 'target_temp_low') %}"
          "{% set t = state_attr('" + CLIMATE + "', 'temperature') %}"
          "{{ l if l is not none else (t if mode == 'heat' else (t - 4 if t is not none else none)) }}",
    "hi": "{% set h = state_attr('" + CLIMATE + "', 'target_temp_high') %}"
          "{% set t = state_attr('" + CLIMATE + "', 'temperature') %}"
          "{{ h if h is not none else (t if mode == 'cool' else (t + 4 if t is not none else none)) }}",
    "ok": "{{ mode in ['heat', 'cool', 'heat_cool'] and lo is number and hi is number }}",
    "blower": "{{ is_state('binary_sensor." + T + "_heat_call_w1', 'on') or "
              "is_state('binary_sensor." + T + "_cool_call_y1', 'on') or "
              "is_state('binary_sensor." + T + "_fan_call_g', 'on') }}",
    "heating": "{{ act == 'heating' or mode == 'heat' or (mode != 'cool' and act != 'cooling' and "
               "states('" + OUTSIDE[0] + "') | float(60) < 60) }}",
    "up": _floor_list(UPSTAIRS),
    "main": _floor_list(MAIN_FLOOR),
    "diff": "{{ ((up | sum / up | count) - (main | sum / main | count)) | round(2) if up and main else none }}",
}


def bedroom_level(fan, room):
    return (_cur(fan) + "{% set t = states('" + room + "') | float(none) %}"
            "{% if not ok or t is none or t <= lo + 1 %}0"
            "{% elif t >= hi or (cl >= 2 and t > hi - 0.5) %}2"
            "{% elif t >= hi - 1 or (on and t > hi - 2) or (act == 'cooling' and t >= (lo + hi) / 2) %}1"
            "{% else %}0{% endif %}")


def stairs_level(fan):
    return (_cur(fan) + "{% if not ok or diff is none %}0{% else %}{% set a = diff | abs %}"
            "{% set need = blower or (diff > 0 and (up | max >= hi - 1 or main | min <= lo + 1)) or "
            "(diff < 0 and (up | min <= lo + 1 or main | max >= hi - 1)) %}"
            "{% if not need %}0{% elif a >= 4 or (cl >= 2 and a > 3) %}2"
            "{% elif a >= 2 or (on and a > 1) %}1{% else %}0{% endif %}{% endif %}")


def fan_vars(key, name, fan, room):
    """Per-fan decision, as automation-level variables suffixed with the fan's key (rendered before the
    conditions, so the automation only runs, and only logs, when some fan needs a command)."""
    hold, cmd = fan_helpers(key)
    dir_t = "forward" if room else "{{ 'forward' if ((diff | float(0)) > 0) == heating else 'reverse' }}"
    v = {f"lvl_{key}": bedroom_level(fan, room) if room else stairs_level(fan),
         f"dir_{key}": dir_t,
         f"on_{key}": "{{ is_state('" + fan + "', 'on') }}",
         f"cl_{key}": _cur(fan) + "{{ cl }}",
         f"cdir_{key}": "{{ state_attr('" + fan + "', 'direction') }}"}
    v[f"act_{key}"] = (
        "{% set held = (state_attr('" + hold + "', 'timestamp') | float(0)) > now().timestamp() %}"
        "{% set since = now().timestamp() - (state_attr('" + cmd + "', 'timestamp') | float(0)) %}"
        "{% set lvl = lvl_" + key + " | int %}"
        "{{ states('" + fan + "') in ['on', 'off'] and not held and since >= " + str(CMD_GAP_S) + " and "
        "((lvl == 0 and on_" + key + " and since >= " + str(MIN_RUN_S) + ") or "
        "(lvl > 0 and (not on_" + key + " or cl_" + key + " != lvl or cdir_" + key + " != dir_" + key + "))) }}")
    return v


def fan_sequence(key, name, fan, room):
    _hold, cmd = fan_helpers(key)
    lvl, d = f"lvl_{key} | int", f"dir_{key}"
    if room:
        why = ("room {{ states('" + room + "') | float(0) | round(1) }}°, range {{ lo | round(0) | int }}-"
               "{{ hi | round(0) | int }}°")
    else:
        why = ("upstairs {{ (up | sum / up | count) | round(1) if up else '?' }}°, main floor "
               "{{ (main | sum / main | count) | round(1) if main else '?' }}°")
    return {"if": [{"condition": "template", "value_template": "{{ act_" + key + " }}"}], "then": [
        {"action": "input_datetime.set_datetime", "target": {"entity_id": cmd},
         "data": {"timestamp": "{{ now().timestamp() }}"}},
        {"if": [{"condition": "template", "value_template": "{{ " + lvl + " == 0 }}"}],
         "then": [{"action": "fan.turn_off", "target": {"entity_id": fan}}],
         "else": [{"action": "fan.turn_on", "target": {"entity_id": fan},
                   "data": {"percentage": "{{ [0, %d, %d][%s] }}" % (PCT[1], PCT[2], lvl)}},
                  {"if": [{"condition": "template", "value_template": "{{ cdir_" + key + " != " + d + " }}"}],
                   "then": [{"delay": {"seconds": 3}},
                            {"action": "fan.set_direction", "target": {"entity_id": fan},
                             "data": {"direction": "{{ " + d + " }}"}}]}]},
        {"action": "logbook.log", "data": {
            "name": "Thermostat fans", "entity_id": fan,
            "message": name + " fan {{ ['off', 'low', 'medium'][" + lvl + "] }}"
                       "{{ (' ' ~ " + d + ") if " + lvl + " > 0 else '' }} (" + why + ")"}},
    ]}


fan_hold_set = ("{% set s = states('" + NIGHT_START + "') %}{% set e = states('" + NIGHT_END + "') %}"
                "{% set c = now().strftime('%H:%M:%S') %}"
                "{% set night = (s <= c < e) if s <= e else (c >= s or c < e) %}"
                "{% if night %}{% set end = today_at(e) %}"
                "{{ (end if end > now() else end + timedelta(days=1)).timestamp() }}"
                "{% else %}{{ (now() + timedelta(hours=" + str(HOLD_HOURS) + ")).timestamp() }}{% endif %}")

fans_automation = {
    "id": "thermostat_fans",
    "alias": "Thermostat fans",
    "description": "Runs the ceiling fans with the thermostat (bedroom comfort, stairs fan evens out floors). "
                   "Managed by thermostat/homeassistant/deploy.py - edits here get overwritten.",
    "mode": "single", "max_exceeded": "silent",
    "triggers": [{"trigger": "time_pattern", "minutes": "/1"},
                 {"trigger": "state", "entity_id": [f"binary_sensor.{T}_heat_call_w1",
                                                    f"binary_sensor.{T}_cool_call_y1",
                                                    f"binary_sensor.{T}_fan_call_g"]}],
    # The decisions are automation-level variables, so the condition below can see them: HA only records a
    # run (logbook, traces) when a fan actually needs a command, not every minute.
    "variables": {**fan_common, **{k: v for f in FANS for k, v in fan_vars(*f).items()}},
    "conditions": [{"condition": "template", "value_template":
                    "{{ is_state('" + FAN_MASTER_ID + "', 'on') and (" + " or ".join(f"act_{f[0]}" for f in FANS) + ") }}"}],
    "actions": [fan_sequence(*f) for f in FANS],
}

fans_manual_automation = {
    "id": "thermostat_fans_manual",
    "alias": "Thermostat fans: hands off after a manual change",
    "description": f"A fan changed by anything other than 'Thermostat fans' is left alone for {HOLD_HOURS} h, "
                   "or until Night ends if changed at night. Managed by thermostat/homeassistant/deploy.py.",
    "mode": "queued",
    # A bare state trigger also fires on attribute changes (speed, direction).
    "triggers": [{"trigger": "state", "entity_id": fan, "id": key} for key, _n, fan, _r in FANS],
    "conditions": [{"condition": "template", "value_template":
                    "{% set f, t = trigger.from_state, trigger.to_state %}"
                    "{{ f.state in ['on', 'off'] and t.state in ['on', 'off'] and (f.state != t.state or "
                    "(t.state == 'on' and (f.attributes.percentage != t.attributes.percentage or "
                    "f.attributes.direction != t.attributes.direction))) }}"}],
    "actions": [{"choose": [{
        "conditions": [{"condition": "trigger", "id": key},
                       {"condition": "template", "value_template":
                        "{{ now().timestamp() - (state_attr('" + fan_helpers(key)[1] + "', 'timestamp') | float(0)) > "
                        + str(OWN_CHANGE_S) + " }}"},
                       {"condition": "template", "value_template":
                        "{{ " + json.dumps(FAN_FIX_BUTTONS[key]) + " | map('states') | map('as_timestamp', 0) "
                        "| select('>', now().timestamp() - " + str(OWN_CHANGE_S) + ") | list | count == 0 }}"}],
        "sequence": [{"action": "input_datetime.set_datetime", "target": {"entity_id": fan_helpers(key)[0]},
                      "data": {"timestamp": fan_hold_set}},
                     {"action": "logbook.log", "data": {
                         "name": "Thermostat fans", "entity_id": fan,
                         "message": name + " fan changed by hand: hands off until {{ (state_attr('"
                                    + fan_helpers(key)[0] + "', 'timestamp') | timestamp_custom('%-I:%M %p')) }}"}}],
    } for key, name, fan, _r in FANS]}],
}


# --------------------------------------------------------------------------- dashboard
def heading(text, icon):
    return {"type": "heading", "heading": text, "icon": icon}


def tile(entity, name=None, **kw):
    return {"type": "tile", "entity": entity, **({"name": name} if name else {}), **kw}


def problem(entity, name):
    return {"type": "conditional", "conditions": [{"condition": "state", "entity": entity, "state": "on"}],
            "card": tile(entity, name, color="red")}


room_entities = [{"entity": e, "name": n} for e, n in ROOMS + [OUTSIDE]]

now_section = {"type": "grid", "cards": [
    heading("Thermostat", "mdi:thermostat"),
    {"type": "thermostat", "entity": CLIMATE, "features": [
        {"type": "climate-hvac-modes", "hvac_modes": ["off", "heat", "cool", "heat_cool"]},
        {"type": "climate-fan-modes", "style": "icons"}]},
    tile(f"select.{T}_control_room", "Regulating to", features=[{"type": "select-options"}]),
    *[problem(e, title) for _t, e, title, *_ in ALERTS],
    tile(f"binary_sensor.{T}_ac_locked_out", "AC locked out (cold outside)"),
    {"type": "conditional", "conditions": [{"condition": "state", "entity": f"binary_sensor.{T}_paused_door_open",
                                            "state": "on"}],
     "card": tile(f"binary_sensor.{T}_paused_door_open", "Paused: door open", color="amber")},
    tile(DOORS, "Exterior doors"),
    tile(f"sensor.{T}_filter_runtime", "Filter hours"),
    {"type": "button", "entity": f"button.{T}_filter_replaced", "name": "Filter replaced",
     "icon": "mdi:air-filter", "tap_action": {"action": "none"},
     "hold_action": {"action": "perform-action", "perform_action": "button.press",
                     "target": {"entity_id": f"button.{T}_filter_replaced"}}},
]}

rooms_section = {"type": "grid", "column_span": 2, "cards": [
    heading("Rooms", "mdi:home-thermometer"),
    {"type": "history-graph", "title": "Last 24 hours", "hours_to_show": 24, "entities": room_entities},
    {"type": "statistics-graph", "title": "Last 30 days (daily min / mean / max of each room)",
     "days_to_show": 30, "period": "day", "chart_type": "line", "stat_types": ["mean"],
     "entities": [e["entity"] for e in room_entities]},
    {"type": "history-graph", "title": "Thermostat vs. the room it regulates to (48 h)", "hours_to_show": 48,
     "entities": [{"entity": CLIMATE, "name": "Thermostat"},
                  {"entity": f"sensor.{T}_control_temperature", "name": "Control temperature"}]},
]}

use_section = {"type": "grid", "column_span": 2, "cards": [
    heading("HVAC use", "mdi:chart-bar"),
    {"type": "statistics-graph", "title": "Runtime per day (hours)", "days_to_show": 30, "period": "day",
     "chart_type": "bar", "stat_types": ["change"],
     "entities": [{"entity": f"sensor.{T}_heating_runtime", "name": "Heat"},
                  {"entity": f"sensor.{T}_cooling_runtime", "name": "Cool"},
                  {"entity": f"sensor.{T}_blower_runtime", "name": "Blower"}]},
    {"type": "statistics-graph", "title": "Runtime per month (hours)", "days_to_show": 365, "period": "month",
     "chart_type": "bar", "stat_types": ["change"],
     "entities": [{"entity": f"sensor.{T}_heating_runtime", "name": "Heat"},
                  {"entity": f"sensor.{T}_cooling_runtime", "name": "Cool"}]},
    {"type": "statistics-graph", "title": "Heating vs. outdoor temperature (per day)", "days_to_show": 60,
     "period": "day", "chart_type": "line", "stat_types": ["change", "mean"],
     "entities": [{"entity": f"sensor.{T}_heating_runtime", "name": "Heating hours"},
                  {"entity": OUTSIDE[0], "name": "Outside (mean)"}]},
    {"type": "statistics-graph", "title": "Cycles per day", "days_to_show": 30, "period": "day",
     "chart_type": "bar", "stat_types": ["change"],
     "entities": [{"entity": f"sensor.{T}_heating_cycles", "name": "Heat"},
                  {"entity": f"sensor.{T}_cooling_cycles", "name": "Cool"}]},
    {"type": "history-graph", "title": "Equipment calls (48 h)", "hours_to_show": 48,
     "entities": [{"entity": f"binary_sensor.{T}_heat_call_w1", "name": "Heat (W1)"},
                  {"entity": f"binary_sensor.{T}_cool_call_y1", "name": "Cool (Y1)"},
                  {"entity": f"binary_sensor.{T}_fan_call_g", "name": "Fan (G)"}]},
]}

settings_section = {"type": "grid", "cards": [
    heading("Settings", "mdi:cog"),
    {"type": "entities", "entities": [
        f"switch.{T}_freeze_protection", f"number.{T}_freeze_protection_below",
        f"switch.{T}_ac_lockout_when_cold_outside", f"number.{T}_ac_off_below_outside",
        f"number.{T}_fault_after", f"number.{T}_filter_change_after",
        f"switch.{T}_circulate_when_rooms_disagree", f"number.{T}_all_rooms_condition_beyond",
        f"number.{T}_heat_cool_changeover_delay", f"number.{T}_sensor_offset"]},
    {"type": "entities", "title": "Door pause", "entities": [
        f"switch.{T}_pause_when_a_door_is_open", f"number.{T}_door_pause_after",
        {"entity": DOORS, "name": "Exterior doors (any open)"},
        f"binary_sensor.{T}_paused_door_open"]},
    {"type": "entities", "title": "All rooms holds", "entities": [
        {"entity": sw, "name": n} for _e, sw, n in _HELD
    ]},
    {"type": "entities", "title": "Bedrooms at night", "entities": [
        {"entity": f"switch.{T}_prioritize_bedrooms_at_night", "name": "Prioritize bedrooms at night"},
        {"entity": f"time.{T}_night_starts", "name": "Night starts"},
        {"entity": f"time.{T}_night_ends", "name": "Night ends"},
        {"entity": f"binary_sensor.{T}_bedrooms_prioritized_night", "name": "Prioritizing bedrooms now"},
        {"type": "section", "label": "Bedrooms"},
        *[{"entity": sw.replace("_all_rooms_", "_bedroom_", 1), "name": n} for _e, sw, n in _HELD],
    ]},
    {"type": "entities", "title": "Screen", "entities": [
        f"light.{T}_backlight", f"number.{T}_screen_brightness", f"number.{T}_screen_dim_brightness",
        f"number.{T}_screen_dim_after"]},
    {"type": "entities", "title": "Device", "entities": [
        f"binary_sensor.{T}_base_board", f"binary_sensor.{T}_24_vac_power", f"sensor.{T}_wi_fi_signal",
        f"sensor.{T}_uptime", f"sensor.{T}_esphome_version", f"button.{T}_restart"]},
]}

fans_section = {"type": "grid", "cards": [
    heading("Ceiling fans", "mdi:ceiling-fan"),
    tile(FAN_MASTER_ID, "Use ceiling fans"),
    *[tile(fan, name, features=[{"type": "fan-speed"}, {"type": "fan-direction"}]) for _k, name, fan, _r in FANS],
    {"type": "entities", "title": "Hands off until (after a manual change)",
     "entities": [{"entity": fan_helpers(k)[0], "name": n} for k, n, _f, _r in FANS]},
    {"type": "entities", "title": "HA shows a fan wrong? (fixes HA, sends nothing)",
     "entities": [e for k, n, _f, _r in FANS for e in (
         {"type": "section", "label": n},
         {"entity": FAN_FIX_BUTTONS[k][1], "name": "Direction is wrong"},
         {"entity": FAN_FIX_BUTTONS[k][0], "name": "On/off is wrong"})]},
    {"type": "history-graph", "title": "Fans vs. blower (48 h)", "hours_to_show": 48,
     "entities": [{"entity": f, "name": n} for _k, n, f, _r in FANS]
                 + [{"entity": f"binary_sensor.{T}_fan_call_g", "name": "Fan (G)"},
                    {"entity": f"binary_sensor.{T}_heat_call_w1", "name": "Heat (W1)"},
                    {"entity": f"binary_sensor.{T}_cool_call_y1", "name": "Cool (Y1)"}]},
    {"type": "logbook", "title": "What the fans did", "hours_to_show": 48,
     "target": {"entity_id": [f for _k, _n, f, _r in FANS]}},
]}

dashboard = {"title": "Thermostat", "views": [{
    "title": "Thermostat", "path": "hvac", "icon": "mdi:thermostat", "type": "sections", "max_columns": 4,
    "sections": [now_section, *([fans_section] if FANS else []), rooms_section, use_section, settings_section]}]}


# --------------------------------------------------------------------------- deploy
def rest(path, body):
    req = urllib.request.Request(f"http{TLS}://{HA}/api/{path}", json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


ws = websocket.create_connection(f"ws{TLS}://{HA}/api/websocket")
ws.recv()
ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
if json.loads(ws.recv()).get("type") != "auth_ok":
    sys.exit("Home Assistant rejected HA_TOKEN")
_n = 0


def call(msg):
    global _n
    _n += 1
    ws.send(json.dumps({"id": _n, **msg}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == _n:
            return r


def ensure_helper(domain, name, icon, **kw):
    """Create an input_* helper if it isn't there. Returns (entity_id, created)."""
    for h in call({"type": f"{domain}/list"})["result"]:
        if h.get("name") == name:
            return f"{domain}.{h['id']}", False
    r = call({"type": f"{domain}/create", "name": name, "icon": icon, **kw})
    assert r.get("success"), r
    return f"{domain}.{r['result']['id']}", True


def state(entity):
    req = urllib.request.Request(f"http{TLS}://{HA}/api/states/{entity}", headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def render(template):
    req = urllib.request.Request(f"http{TLS}://{HA}/api/template", json.dumps({"template": template}).encode(),
                                 method="POST", headers={"Authorization": f"Bearer {TOKEN}",
                                                         "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode().strip()


def service(domain, svc, data):
    return rest(f"services/{domain}/{svc}", data)


def update_room_helpers():
    """Point each "Thermostat room <name>" template helper at ROOM_SOURCES (skipped when already current)."""
    flow = f"http{TLS}://{HA}/api/config/config_entries/options/flow"
    hdr = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    for key in ROOM_SOURCES:
        ce = call({"type": "config/entity_registry/get", "entity_id": f"sensor.{T}_room_{key}"}).get("result")
        if not ce or ce.get("platform") != "template" or not ce.get("config_entry_id"):
            sys.exit(f"sensor.{T}_room_{key} isn't a template helper in HA. Create it first (see README.md).")
        r = rest_raw(flow, {"handler": ce["config_entry_id"]}, hdr)
        current = r["data_schema"][0]["description"]["suggested_value"]
        want = room_template(key)
        if current == want:
            urllib.request.urlopen(urllib.request.Request(f"{flow}/{r['flow_id']}", headers=hdr, method="DELETE"))
            print("room helper:", key, "unchanged")
            continue
        out = rest_raw(f"{flow}/{r['flow_id']}", {"state": want, "device_class": "temperature",
                                                   "state_class": "measurement", "unit_of_measurement": "°F"}, hdr)
        print("room helper:", key, out.get("type"))


def rest_raw(url, body, hdr):
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), hdr), timeout=30) as r:
        return json.loads(r.read())


update_room_helpers()

master_new = False
if FANS:
    master, master_new = ensure_helper("input_boolean", FAN_MASTER, "mdi:ceiling-fan")
    assert master == FAN_MASTER_ID, master
    for key, name, fan, _room in FANS:
        for eid, label in zip(fan_helpers(key), ("Thermostat fan hold", "Thermostat fan command")):
            got, new = ensure_helper("input_datetime", f"{label} {key}", "mdi:ceiling-fan-light"
                                     if "hold" in label else "mdi:clock-outline", has_date=True, has_time=True)
            assert got == eid, (got, eid)
            # A fan already on when the hold helper is first made was set by hand: start out hands-off.
            if new and "hold" in label and state(fan)["state"] == "on":
                ts = render(fan_hold_set)
                service("input_datetime", "set_datetime", {"entity_id": eid, "timestamp": float(ts)})
                print("hands off (fan was on at first deploy):", fan, "until", render(
                    "{{ %s | timestamp_custom('%%a %%-I:%%M %%p') }}" % ts))
    print("helpers ok; master", "created" if master_new else "exists")

groups, key_of = {}, {}
for line in render(STUCK_DISCOVER).splitlines():
    plat, e, ids, maker = (line.split(" ", 3) + [""])[:4]
    key_of[e] = hw_key(ids)
    if e in STUCK_IGNORE or e.startswith(STUCK_IGNORE_PREFIX):
        continue
    groups.setdefault(key_of[e], []).append((plat, e, STUCK_MIN_BY_MAKER.get(maker.strip(), STUCK_MIN[plat])))
room_covered = set()
for srcs in ROOM_SOURCES.values():
    keys = {key_of.get(e, e) for e, _m, f in srcs if not f}
    if len(keys) == 1:
        room_covered |= keys
stuck_groups = [sorted(g, key=lambda x: x[0] != "mqtt") for k, g in groups.items() if k not in room_covered]
print("stuck-sensor alert watches", len(stuck_groups), "sensors:",
      ", ".join("+".join(e for _p, e, _m in g) for g in stuck_groups))
for a in (automation, *((fans_automation, fans_manual_automation) if FANS else ()),
          *((floor_automation,) if FLOOR else ()), *((stuck_automation(stuck_groups),) if stuck_groups else ())):
    print("automation:", a["id"], rest(f"config/automation/config/{a['id']}", a))
if master_new:  # first deploy: switch it on
    service("input_boolean", "turn_on", {"entity_id": FAN_MASTER_ID})

existing = [d["url_path"] for d in call({"type": "lovelace/dashboards/list"})["result"]]
if "thermostat-hvac" not in existing:
    print("create:", call({"type": "lovelace/dashboards/create", "url_path": "thermostat-hvac", "title": "Thermostat",
                           "icon": "mdi:thermostat", "show_in_sidebar": True, "require_admin": False,
                           "mode": "storage"}).get("success"))
print("save:", call({"type": "lovelace/config/save", "url_path": "thermostat-hvac", "config": dashboard}).get("success"))
