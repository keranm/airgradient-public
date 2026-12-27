# AirGradient Public Location for Home Assistant

Follow any **public air-quality sensor from the [AirGradient map](https://www.airgradient.com/map)**
in Home Assistant — no AirGradient account and no API token required — and show it on your
dashboard with an animated, AirGradient-map-style card.

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=keranm&repository=airgradient-public&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open the AirGradient Public Location repository in HACS on your Home Assistant instance.">
  </a>
</p>

<p align="center">
  <img src="images/card-good.png" alt="AirGradient Map Card — Good" width="480">
</p>

The card's whole scene — sky, hills, and the mascot's mood — shifts with the US EPA PM2.5
category, so a glance tells you the air quality before you read a number.

| | | |
|---|---|---|
| ![Good](images/card-good.png) | ![Moderate](images/card-moderate.png) | ![Unhealthy for Sensitive Groups](images/card-usg.png) |
| **Good** | **Moderate** | **Unhealthy for Sensitive Groups** |
| ![Unhealthy](images/card-unhealthy.png) | ![Very Unhealthy](images/card-very-unhealthy.png) | ![Hazardous](images/card-hazardous.png) |
| **Unhealthy** | **Very Unhealthy** | **Hazardous** |

---

## What this is

The **official [AirGradient integration](https://www.home-assistant.io/integrations/airgradient/)**
only talks to a monitor you own, over your local network (you give it the device's IP). It
cannot pull data from other people's public sensors on the map.

This project does the opposite: it reads the **token-free public API** so you can follow a
sensor that belongs to someone else — for example the one two streets away — without owning
any hardware. The two integrations happily run side by side.

One HACS install gives you **both** halves:

### 1. Integration (`airgradient_public`)
Polls the AirGradient public API for one location and creates sensors:

- **PM2.5**, **PM10**, **PM1** (µg/m³)
- **Air quality index** — US AQI, computed from the EPA May-2024 PM2.5 breakpoints, with a
  `category` attribute (`good` … `hazardous`)
- **CO₂** (ppm), **Temperature** (°C), **Humidity** (%)
- **TVOC index**, **NOx index**
- **PM0.3 count** and **Wi-Fi signal** (disabled by default, as diagnostics)

All measurements enable long-term statistics, so Home Assistant records history for the
charts (see below) and for use anywhere else in HA.

### 2. Lovelace card (`custom:airgradient-map-card`)
Bundled with the integration and auto-registered — **no separate dashboard resource to add.**

The card is the [Air Quality Scene Card](https://github.com/keranm/air-quality-scene-card),
registered under its own tag. It is generated from a tagged release of that card, so both get
every fix. If you also install the scene card from HACS, the two don't interfere.

- **Compact view** (shown above): an animated scene — drifting clouds, a bobbing mascot
  whose face and colour follow the air-quality category — with the current reading and a chip
  for every other reading the location reports.
- **Tap to expand** into a detail sheet with:
  - a **24-hour chart** (colour-coded by category),
  - **last 12 h** and **last 24 h** averages,
  - a **WHO annual-guideline** comparison (how many × the 5 µg/m³ guideline),
  - a **cigarettes-equivalent** figure,
  - a **10-days-by-hour heatmap**, and
  - a 24-hour chart for every other reading.
- A `square` layout, PM2.5 / CO₂ / PM10 / VOC / NOx headlines, and an optional WHO scale.

---

## Installation

### HACS (recommended)

The quickest way — click the button, which opens your Home Assistant with this repository
pre-filled in HACS:

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=keranm&repository=airgradient-public&category=integration)

Then click **Download**, and **restart Home Assistant** (Settings → System → ⋮ → Restart) —
HACS only downloads the files; Home Assistant loads the new integration on restart.

<details>
<summary>Or add it manually as a custom repository</summary>

1. In HACS, open the three-dot menu → **Custom repositories**.
2. Add `https://github.com/keranm/airgradient-public` with category **Integration**.
3. Find **AirGradient Public Location** in HACS, click **Download**.
4. **Restart Home Assistant.**

</details>

### Manual

Copy `custom_components/airgradient_public` into your `config/custom_components/` folder and
restart Home Assistant.

---

## Setup

### Add the integration

1. **Settings → Devices & Services → Add Integration → “AirGradient Public Location”.**
2. Pick a location from the list. It shows the 25 public locations nearest your Home
   Assistant home location, with distance and whether each monitor is indoor or outdoor. The
   integration names the device automatically.
3. To follow one further away, choose **Enter a location ID instead**.

**Not every sensor on the map can be followed.** The map also shows SensorCommunity sensors,
and some AirGradient monitors whose owners keep them private. AirGradient's public API serves
neither (about 3,000 locations are on it), so their IDs answer "not found". If a location you
follow later disappears from the API, Home Assistant raises a Repair notice saying so.

**Finding a location ID by hand:** open the sensor on the [AirGradient map](https://www.airgradient.com/map),
then confirm the ID via the API:

```
https://api.airgradient.com/public/api/v1/world/locations/<ID>/measures/current
```

To search by name, fetch every public sensor and look for yours:

```
https://api.airgradient.com/public/api/v1/world/locations/measures/current
```

> ⚠️ The `loc=` number in the map page URL is **not** the location ID. Use the `locationId`
> field returned by the API.

### Add the card

After the integration is set up, the card is available in the dashboard card picker as
**“AirGradient Map Card”** (search “AirGradient”). Or add it by YAML:

```yaml
type: custom:airgradient-map-card
entity: sensor.<your_location>_pm2_5
```

The card auto-discovers every other reading from the **same device**, so `entity` is the
only required option.

> 💡 **After installing or updating the card**, hard-refresh your browser once
> (**Cmd/Ctrl + Shift + R**) so it loads the new JavaScript. This is normal for any HACS
> frontend card.

#### Card options

| Option | Required | Description |
|---|---|---|
| `entity` | ✅ | The sensor to display: PM2.5, or CO₂, PM10, TVOC index or NOx index. |
| `name` | – | Override the title (defaults to the device name). |
| `view` | – | `scene` (default) or `square`. |
| `standard` | – | `epa` (default) or `who`, for PM2.5 and PM10. |
| `chips` | – | `auto` (default), `minimal`, or a list of reading keys. |

The card has every option of the
[Air Quality Scene Card](https://github.com/keranm/air-quality-scene-card#options); the
visual editor shows them all.

---

## How the history charts work

The AirGradient public API only serves the **current** reading for sensors you don't own, so
the card builds its charts from **Home Assistant's own recorder statistics**. This means the
charts **start empty and fill in over time**:

- the **24-hour chart** after a few hours,
- the **10-day heatmap** and the **30-day WHO / cigarette** figures over the following days.

The compact card, of course, is live immediately.

*(If you also own an AirGradient sensor, an account token could unlock server-side history —
a possible future enhancement.)*

---

## Try the different states

To preview how the card looks in each category without waiting for the air to actually get
worse, use **Developer Tools → States**: pick your PM2.5 entity, set its **State** to one of
the values below, and click **Set state**. The card recolours instantly. (The integration
re-polls every few minutes and will restore the real value.)

| Set state to | Category |
|---|---|
| `2` | Good |
| `20` | Moderate |
| `45` | Unhealthy for Sensitive Groups |
| `80` | Unhealthy |
| `200` | Very Unhealthy |
| `300` | Hazardous |

---

## Options

- **Update interval** (default 3 minutes): Settings → Devices & Services →
  AirGradient Public Location → **Configure**.

## Notes on methodology

- **AQI categories** use the [US EPA May-2024 PM2.5 breakpoints](https://www.airnow.gov/aqi/aqi-basics/).
- **WHO comparison** uses the 2021 annual PM2.5 guideline of **5 µg/m³**.
- **Cigarette equivalent** uses the [Berkeley Earth](https://berkeleyearth.org/air-pollution-and-cigarette-equivalence/)
  rule of thumb: a day breathing **22 µg/m³** of PM2.5 ≈ one cigarette.

## Attribution

Air quality data is provided by [AirGradient](https://www.airgradient.com/) under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). This project is not
affiliated with or endorsed by AirGradient; the card artwork is original.

## Development

```sh
sh script/install_test_deps.sh
ruff check . && ruff format --check .
pytest -q
```

The install script holds Home Assistant's own libraries to the versions the pinned Home Assistant
release uses, so a new upstream library release can't break the tests on its own.

The bundled card in `custom_components/airgradient_public/www/` is generated. Don't edit it:
fix the card in [air-quality-scene-card](https://github.com/keranm/air-quality-scene-card),
release it, then run `script/sync_card.py <tag>`. CI fails if the copy differs from that
release.
