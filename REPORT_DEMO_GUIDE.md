# VINYASA Report Demonstration Guide

These values are designed for the current backend. They use geographic coordinates
in `[longitude, latitude]` order. The backend converts them to local metres.

## Local application and persistence behavior

- Frontend: `http://127.0.0.1:5175/`
- Backend health: `http://127.0.0.1:8000/health`
- Backend readiness: `http://127.0.0.1:8000/ready`

The application uses locally signed guest sessions and owner-scoped files.
It does not use Supabase, PostgreSQL, or cloud Storage. The backend readiness
endpoint checks the private local storage directory; it does not claim cloud
connectivity.

## Current live Results Studio demo

The current release was used to create and render this project in the Results
Studio. Its saved project label is `VINYASA Triangle Massing Demo`; the
coordinates below define a rectangle.

Manual coordinates, one `longitude,latitude` pair per line:

```text
77.5945,12.9715
77.5957,12.9715
77.5957,12.9725
77.5945,12.9725
77.5945,12.9715
```

Planning values:

- Plot length: `15 m`
- Plot width: `10 m`
- Road width: `6 m`
- Setback: `2 m`
- Open space: `10%`
- Plot orientation: `Automatic`
- Requested plot count: `18`
- Land type: `residential`
- Government rule set: `Structural checks only`
- Applicable planning area: `Unknown`

The live result reported **14,403.65 m²** and **18 plots**. Both the 2D
masterplan and 3D model rendered in the current browser session. Those views
were visually verified but no new PNG screenshot was saved in this run.

Live verification on the current backend created a guest-owned project and
generated a saved professional layout from the rectangular coordinates below.
The actual response reported **12,006.39 m²**, **64 plots**, and returned a
downloadable GLB (80,196 bytes, valid GLB magic header). The project was then
retrieved and its GLB asset listed through the authenticated API. The
owner-isolation check denied retrieval from a second guest. This verifies local
filesystem persistence for that running backend; it does not verify another
browser profile's guest session or cloud persistence.

To reproduce a screen manually, open the frontend URL and select **Map**,
**Coordinate**, or **Survey** under **Start with a method**. The map and
coordinate workflows accept the same coordinates listed below; the survey
workflow accepts them as a CSV. After generation, the result page contains the
backend measurements, 2D masterplan, and 3D model. Capture only pages that actually render successfully, and distinguish saved
local projects from non-persistent previews.
Save report captures under `docs/report_screenshots/`.

## Rectangular land example

Project name: `Rectangular North Parcel`

CSV or manual coordinates:

```text
longitude,latitude
77.1000,12.9000
77.1010,12.9000
77.1010,12.9010
77.1000,12.9010
77.1000,12.9000
```

Uniform planning values:

- Plot width: `10 m`
- Plot length: `10 m`
- Road width: `4 m`
- Setback: `1 m`
- Open space: `10%`
- Preferred orientation: `normal`
- Land use: `residential`
- Planning area: `unknown`
- Government rule set: `structural`

The live saved-layout verification used `professional` planning mode and the
values above. It produced 64 plots; the project and GLB are stored in the local
private `data/` directory under that guest's owner ID. From the application,
create a project with this boundary to make it visible in your own guest
workspace.

## Irregular land example

Project name: `Irregular South Parcel`

CSV or manual coordinates:

```text
longitude,latitude
77.1000,12.8900
77.1022,12.8901
77.1028,12.8915
77.1015,12.8928
77.0996,12.8920
77.1000,12.8900
```

Use:

- Plot width: `8 m`
- Plot length: `12 m`
- Road width: `4 m`
- Setback: `1 m`
- Open space: `10%`
- Preferred orientation: `auto`
- Land use: `residential`
- Planning area: `unknown`

## Uniform layout

Use the rectangular boundary above with:

- Plot width: `10 m`
- Plot length: `10 m`
- Road width: `4 m`
- Setback: `1 m`
- Open space: `10%`
- Preferred orientation: `normal`

Capture the 2D masterplan and 3D model after the backend response returns.

## Mixed plot-size layout

Use the rectangular boundary above and select mixed plot sizes:

| Category | Width | Length | Quantity |
|---|---:|---:|---:|
| Small | 10 m | 10 m | 4 |
| Large | 15 m | 10 m | 2 |

Use road width `4 m`, setback `1 m`, open space `10%`, and orientation `normal`.
The mixed-size API requires every requested category to fit. The backend will
reject the request if the available geometry cannot place the full quantity.

## Individual customized plot

Use the generated rectangular uniform or mixed layout. Select `PLOT_001`.

Original plot dimensions:

- Width: `10 m`
- Length: `10 m`

Confirmed customization for a valid demonstration:

- New width: `8 m`
- New length: `8 m`
- Lock: enabled

This is a valid shrink and can be used for original-versus-customized comparison.

For an infeasibility demonstration:

- Attempt width: `30 m`
- Attempt length: `30 m`

The backend should reject the modification because it exceeds the available
geometry or overlaps required layout areas. The previous valid layout must remain
visible and unpersisted.

## Backend verification commands

```powershell
Set-Location C:\Users\rothi\3D-LAND\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check:

```powershell
curl.exe http://127.0.0.1:8000/health
curl.exe http://127.0.0.1:8000/ready
curl.exe http://127.0.0.1:8000/docs
```

`/ready` checks writable local session and project-file storage. No database or
cloud credentials are required.
