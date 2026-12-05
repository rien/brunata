# Brunata for Home Assistant

A custom Home Assistant integration that reads the meters of an apartment from [Brunata Online](https://online.brunata.com).

This is an unofficial integration. Brunata does not publish an API. The integration uses the same web API as the Brunata Online portal, which can change without notice.

## What it provides

The integration creates one device, "Brunata", with one sensor per meter that has readings:

| Sensor | Brunata allocation | Unit |
| --- | --- | --- |
| Cold water | K | m³ |
| Hot water | W | m³ |
| Heating energy | M | kWh |
| Heating water volume | S | m³ |

Other meter types get a sensor named after the meter number. Each sensor has the attributes `meter_number`, `reading_date` and `consumption_last_30_days`.

It also imports the hourly readings into the long-term statistics, as external statistics named `brunata:<kind>_<meter number>`, for example `brunata:cold_water_12345678`.

- The first import reads all history that Brunata Online keeps, back to the date you moved in.
- After that, each update adds the complete hours that are not imported yet.
- Each hour holds the last reading measured in that hour, so the statistics use the time of the reading and not the time of the poll.

Use these statistics in the Energy dashboard (water sources) or in a statistics graph card.

The integration polls Brunata Online every 30 minutes. The meters send a reading about once per hour.

## Installation with HACS

1. In HACS, open the menu and select **Custom repositories**.
2. Add `https://github.com/rien/brunata` with the type **Integration**.
3. Download **Brunata** and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and select **Brunata**.
5. Enter the username and password of your Brunata Online account.

Home Assistant stores the credentials. Brunata Online accepts only its own login page as OAuth redirect, so the integration logs in through the login form, like the portal does. When Brunata refuses the stored credentials, Home Assistant asks you to log in again.

## Manual installation

Copy `custom_components/brunata` into the `custom_components` folder of your Home Assistant configuration and restart Home Assistant.

## Development

`dev/docker-compose.yml` starts a Home Assistant container on <http://localhost:8123> with the integration mounted read-only:

```sh
cd dev
docker compose up -d
docker restart brunata-dev-ha   # after a code change
```

`scripts/probe.py` logs in and saves the raw API responses to `scripts/out/`, without the tokens:

```sh
uv run scripts/probe.py
```

Both `dev/config/` and `scripts/out/` are ignored by git, because they contain personal data.

### API notes

- Login: OAuth 2.0 authorization code flow with PKCE, through `online-auth-webservice/v1/rest/authorize` and a Keycloak login form. The access token is valid for 1 hour, the refresh token for 10 hours.
- `GET /online-webservice/v2/rest/consumer/meters` returns every meter with its latest reading. Meters without `superAllocationUnit` are pulse collectors without readings.
- `GET /consumer/meters/{id}/metervalues` returns the readings in a period. It returns at most 600 readings and sets `limited` when it leaves readings out.
- `GET /locales/en/common` holds the names of the meter types (`meterType`), units (`measurementUnit`) and allocation units (`allocationUnitMap`).
