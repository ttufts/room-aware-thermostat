# Home Assistant setup

**You don't need this folder for a working thermostat.** Once the panel is flashed and added through the ESPHome
integration, you can set temperatures, change settings and write your own automations. The only required setup in
Home Assistant (HA) is one helper per room.

`deploy.py` adds the author's alerts, dashboard and room-sensor checks, plus optional ceiling fan and floor heat
automations. **It's an example you have to edit first.** Run unedited, it will fail or point at things you don't have.

| I want | Do |
|---|---|
| A working thermostat with room sensors | Part 1 |
| Just the dashboard | Part 1, then paste [`dashboard.yaml`](dashboard.yaml) |
| Phone alerts, the dashboard, and several sensors per room | Parts 1, 2 and 3 |

## The dashboard

![The dashboard in Home Assistant](../docs/images/ha-dashboard.jpg)

| Runtime and settings | Rooms it holds | Ceiling fans |
|---|---|---|
| ![Runtime charts and settings](../docs/images/ha-dashboard-use.jpg) | ![Room switches](../docs/images/ha-dashboard-rooms.jpg) | ![Fan history and log](../docs/images/ha-dashboard-fans.jpg) |

Room names have been swapped for generic ones. There are two ways to get it:

- **Paste it:** use [`dashboard.yaml`](dashboard.yaml). The steps are at the top of the file. You only need Part 1 first.
  Cards for things you don't have, such as a door group or fans, will show an error until you delete them.
- **Let `deploy.py` make it**, along with the alerts (Parts 2 and 3).

## Part 1: the basics (everyone)

1. Make a template helper for each room. The exact fields and the template to paste are in the comments of
   [`control.yaml`](../firmware/esphome/common/control.yaml).
2. Put the room names and helper entity IDs in `control.yaml`, then build and flash.
3. In HA, go to **Settings > Devices & services**. The panel should be listed as discovered. If not, add the
   **ESPHome** integration with the panel's IP address. The key it asks for is `thermostat_api_key` from your
   `secrets.yaml`.
4. Check that each room on the panel shows the same temperature as in HA.

## Part 2: what `deploy.py` needs first

Do all of these before running it:

- [ ] **Part 1 is done** and the panel is online in HA.
- [ ] **The entity IDs match.** Under Developer tools > States, find `climate.thermostat_thermostat`. If yours is different,
      rename your entities to match, or change `T` and `CLIMATE` in the script.
- [ ] **HA uses °F.** The script's limits and messages assume it.
- [ ] **A room helper for every room**, named `sensor.thermostat_room_<key>`. The script edits these helpers but
      doesn't create them.
- [ ] **An outdoor temperature sensor.**
- [ ] **A door group**, `binary_sensor.thermostat_exterior_doors` (Helpers > Group > Binary sensor group). Without one,
      the door alert never fires and its dashboard cards show an error.
- [ ] **The HA app on your phone**, for alerts. Its name is in Developer tools > Actions: search for `notify.mobile_app_`.
- [ ] **The `notify_phone` script** below. It isn't part of HA, and every alert uses it.
- [ ] **A token from an administrator account**: your profile > Security > Long-lived access tokens.
- [ ] **A backup**: Settings > System > Backups.

### The `notify_phone` script

Go to **Settings > Automations & scenes > Scripts > Create script**, choose **Edit in YAML**, and paste this with your
phone's name. Save it, and check that its entity ID is `script.notify_phone`.

```yaml
alias: Notify phone
mode: queued
max: 20
sequence:
  - action: persistent_notification.create
    data:
      title: "{{ title }}"
      message: "{{ message }} {{ detail | default('') }}"
      notification_id: "{{ tag }}"
  - action: "notify.{{ target | default('mobile_app_YOUR_PHONE') }}"
    continue_on_error: true
    data:
      title: "{{ title }}"
      message: "{{ message }}"
      data:
        tag: "{{ tag }}"
```

Test it in Developer tools > Actions (YAML mode) before going on:

```yaml
action: script.notify_phone
data:
  title: Test
  message: It works
  tag: test
```

## Part 3: edit and run `deploy.py`

### What to edit

| Setting | Change it to |
|---|---|
| `ROOMS` | Your rooms. Keep the first line (the thermostat itself). Names must match `control.yaml` exactly |
| `ROOM_SOURCES` | The real sensor or sensors for each room, and how many minutes a reading stays good |
| `OUTSIDE`, `DOORS` | Your outdoor sensor and door group |
| `ALERT_PHONE`, `DOOR_PHONES` | Your phone or phones, such as `mobile_app_my_phone` |
| `FLOOR` | Your floor heat thermostat, or `""` if you don't have one |
| `FANS` | Your ceiling fans, or `FANS = []` if you don't have any |
| `UPSTAIRS`, `MAIN_FLOOR`, `FAN_FIX_BUTTONS` | Only if you use `FANS` |

**One room uses the same key everywhere.** For a room called "Living Room", the key is `living_room`:

| Where | Looks like |
|---|---|
| `control.yaml` | `room2: "Living Room"` and `room2_entity: sensor.thermostat_room_living_room` |
| HA helper | `sensor.thermostat_room_living_room` |
| `ROOMS` | `(f"sensor.{T}_room_living_room", "Living Room")` |
| `ROOM_SOURCES` | `"living_room": [("sensor.my_living_room_sensor", 60, "")]` |

Every room in `ROOM_SOURCES` must also be in `ROOMS`. If you don't have a room, delete it from both.

**Minutes in `ROOM_SOURCES`:** use a few times your sensor's normal reporting interval. Too short, and a healthy
sensor keeps dropping out. Too long, and a dead sensor keeps steering the heat. Many battery Zigbee sensors only
report hourly when the temperature is steady. The last value is an optional `binary_sensor` that's on when the
reading is stale; otherwise leave it `""`.

### Run it

```sh
python3 -m venv .venv && .venv/bin/pip install websocket-client
export HA_HOST=homeassistant.example.com     # or http://homeassistant.local:8123
export HA_TOKEN=your-token
.venv/bin/python deploy.py
```

Without `http://` in front, it connects over HTTPS. With plain `http://`, the token crosses your network unencrypted, so
only do that at home. Don't save the token in a file that you commit.

It should end with `save: True`. It writes as it goes, so if it stops partway, fix the problem and run it again.
Run it again after any edit, or after adding temperature sensors.

### What it changes in HA

**Running it replaces these, including any edits you made in HA.** Make changes in `deploy.py` instead.

| What | Name |
|---|---|
| The template in each room helper | `sensor.thermostat_room_*` |
| Alerts | Automation "Thermostat alerts" |
| Dead sensor alert, for every Zigbee2MQTT and BTHome temperature sensor in HA | Automation "Temperature sensor stuck" |
| Floor heat, if `FLOOR` is set | Automation "Kitchen floor heat schedule" |
| Ceiling fans, if `FANS` is set | Automations "Thermostat fans" and "Thermostat fans: hands off after a manual change", plus a switch and two date helpers per fan |
| Dashboard | "Thermostat" in the sidebar (`/thermostat-hvac`) |

To undo it, delete those automations, the dashboard and the fan helpers in HA. Keep the room helpers, because the
thermostat reads them. Emptying `FANS` or `FLOOR` later doesn't delete automations that are already there.

## If something's wrong

| Symptom | Cause |
|---|---|
| A room shows `--` on the panel | The entity ID in `control.yaml` doesn't match the helper, or the helper reads "unknown" because its sensor is silent |
| A room reads far too low or high | The helper isn't in °F |
| `Home Assistant rejected HA_TOKEN` | The token was copied wrong or deleted |
| `HTTP Error 401` or `403` | The token isn't from an administrator |
| `... isn't a template helper in HA` | Create that room's helper (Part 1), or check that its key matches |
| SSL or connection error | Wrong address, or HA isn't using HTTPS: put `http://` in front and `:8123` at the end |
| `KeyError` naming a room | That room is in `ROOM_SOURCES` but not in `ROOMS` |
| It ran, but no alerts arrive | Test `script.notify_phone` by hand, then check the phone's name |
| "Entity not found" on the dashboard | That entity has a different name in your HA, or you don't have it. Fix it in `deploy.py` and run it again |
| A room won't heat in "All rooms" | Turn on the "All rooms: <room>" switch. At night, only rooms marked as bedrooms count |
