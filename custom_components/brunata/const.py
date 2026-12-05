"""Constants for the Brunata integration."""

from datetime import timedelta

from homeassistant.const import UnitOfEnergy, UnitOfVolume

DOMAIN = "brunata"

BASE_URL = "https://online.brunata.com"
API_URL = f"{BASE_URL}/online-webservice/v2/rest"
AUTH_URL = f"{BASE_URL}/online-auth-webservice/v1/rest"
CLIENT_ID = "82770188-c92e-4d16-927d-a15c472eda55"
REDIRECT_URI = f"{BASE_URL}/auth-redirect"
OAUTH_SCOPE = "openid profile email"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

UPDATE_INTERVAL = timedelta(minutes=30)
HISTORY_CHUNK = timedelta(days=14)
HISTORY_MAX_EMPTY_CHUNKS = 6
HISTORY_MIN_RANGE = timedelta(days=1)

ALLOCATION_COLD_WATER = "K"
ALLOCATION_HOT_WATER = "W"
ALLOCATION_ENERGY = "M"
ALLOCATION_SECONDARY = "S"

METER_KEYS = {
    ALLOCATION_COLD_WATER: "cold_water",
    ALLOCATION_HOT_WATER: "hot_water",
    ALLOCATION_ENERGY: "heating_energy",
    ALLOCATION_SECONDARY: "heating_volume",
}

# Index in the measurementUnit list of the Brunata locale file
ENERGY_UNITS = {
    2: UnitOfEnergy.WATT_HOUR,
    3: UnitOfEnergy.MEGA_WATT_HOUR,
    4: UnitOfEnergy.GIGA_JOULE,
    7: UnitOfEnergy.KILO_WATT_HOUR,
}
VOLUME_UNITS = {
    8: UnitOfVolume.CUBIC_METERS,
    9: UnitOfVolume.LITERS,
}
