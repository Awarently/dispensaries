# terpene-scraper

Collects FLOWER products from Florida medical dispensary menus (Trulieve and MÜV) and writes one spreadsheet sorted by total terpene % (highest first). Use it from the command line (daily scheduled run) or from the web front end (pick stores by ZIP, run, sort/filter results in the browser).

| Site | Stores | Source |
|---|---|---|
| Trulieve | Any active FL store. Daily default: nearest to ZIP 32162 (currently Summerfield). Store list comes from Trulieve's store API. | Trulieve's own storefront GraphQL feed `/api/graphql` (what the site itself calls) |
| MÜV (Verano) | Any of the 90 open FL stores in `terpene_scraper/muv_stores.py`. Daily default: Lady Lake. | Server-rendered HTML of `muvfl.com/locations/<store>/menu/menu/flower-3485` (no JSON feed is exposed; the Sweed menu is rendered into the page) |

Other chains (Curaleaf, Sunnyside, Fluent, etc.) are not supported yet. Each needs its own module in `terpene_scraper/` plus a robots.txt check, then an entry in `runner.py`.

## Web front end

```bat
cd C:\dev\dispensaries\terpene-scraper
.venv\Scripts\activate
pip install -r requirements.txt
python web.py
```

Or double-click `run_web.bat`. Open http://127.0.0.1:8000.

1. Enter a ZIP and radius, then **Find stores**. Trulieve and MÜV stores are listed nearest first. Type in the filter box to narrow by name or city.
2. Tick up to 8 stores (`TERP_MAX_STORES`) and **Run selected**. The log shows progress. Runs are queued one at a time so each site sees one polite client.
3. Results: sort by any column, filter by min terps %, min THC %, in-stock, or text. **CSV** / **Excel** download that run's files. The URL (`#job=...`) reopens a run's results while the server is up.

Notes:
- Distances: Trulieve distances come from Trulieve's API; MÜV distances are ZIP-centroid to ZIP-centroid (approximate).
- Per-run files go to `runs/<job id>/` (last 20 runs kept; `TERP_RUNS_DIR` to change). Job history is in memory and clears on restart.
- The daily scheduled run (`run.py`) is unchanged and does not use the web UI.
- `TERP_PASSWORD` (and optional `TERP_USER`) turns on HTTP Basic login. Set it whenever the app listens beyond localhost (`python web.py --host 0.0.0.0`).

## VPS deploy (Docker + Traefik)

1. On the VPS: `git clone https://github.com/awarently/dispensaries && cd dispensaries/terpene-scraper`
2. `cp .env.example .env` and set `TERP_HOST` (a DNS A record pointing at the VPS), `TERP_PASSWORD`, and the Traefik values to match your existing setup (`docker network ls`, and another service's labels for entrypoint and cert resolver names).
3. `docker compose up -d --build`, then open `https://<TERP_HOST>` and log in.
4. Update: `git pull && docker compose up -d --build`. Logs: `docker logs -f terpenes`.

No login, no cart/checkout/account URLs, no access-control bypass. Requests are 1-2 s apart with the User-Agent `terpene-scraper/1.0 (personal price comparison; ...)`.

## robots.txt findings (checked 2026-11-07)

- **trulieve.com**: Disallows `/*page=*`, `/*search*`, `/*sort=*`, `/*filter=*`, `/*brand=*` etc. on HTML pages, so the tool does **not** scrape paginated category pages. It explicitly has `Allow: /*graphql`, and the tool uses only `/api/graphql` (POST). Allowed.
- **muvfl.com**: `Disallow: /*?*` for all agents, i.e. any URL with a query string. The flower menu paginates with `?page=2`, `?page=3`. **The tool only fetches page 1 (24 products) per store and refuses pages 2+.** Result: MÜV data is incomplete (page 1 of 3, in the site's default "Most Popular" order). I found no robots-compliant route to the rest (sitemaps contain no menu product URLs). Getting the full menu would need MÜV's permission; the robots check is built into every request and has no override flag.

## Setup (Windows)

```bat
git clone https://github.com/awarently/dispensaries C:\dev\dispensaries
cd C:\dev\dispensaries\terpene-scraper
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Output: `terpenes.csv` and `terpenes.xlsx` in the project folder (overwritten each run; use `--out DIR` to change, `--zip` to change the ZIP for the Trulieve store lookup; the default MÜV store is set by `STORE_SLUG` in `terpene_scraper/muv.py`).

Other flags:
- `python run.py --list-stores --zip 32162 --radius 50` prints nearby stores with their IDs.
- `python run.py --stores trulieve:<code>,muv:ocala` collects those stores instead of the defaults.

Columns: dispensary, store location, brand, product name, subcategory, strain type, weight, price, sale price, THC %, total terpene %, in stock, product URL, date collected. The xlsx has a filter row and a frozen header.

Notes on the data:
- Trulieve flower includes whole flower, minis, ground and pre-rolls (the site's Flower category). Terp % is the batch (variant) shown on the tile; in-stock batches are preferred.
- MÜV THC/terp ranges (`26.50 - 27.72%`) are stored as the upper value. MÜV shows the price for the default size; other sizes cost different amounts.
- Products without a terpene % are skipped and counted in the summary.

## Daily run with Windows Task Scheduler

1. `run_daily.bat` is included. It `cd`s to its own folder and appends output to `run.log`. If you use the venv, change its last line to `".venv\Scripts\python.exe" run.py >> run.log 2>&1`.
2. Open **Task Scheduler** > **Create Task...** (not "Basic Task").
3. **General**: name `Terpene scraper`; choose "Run only when user is logged on" (simplest).
4. **Triggers** > New: Daily, pick a time (e.g. 7:30 AM). Menus change during the day, so once daily is plenty.
5. **Actions** > New: Start a program. Program: `C:\dev\dispensaries\terpene-scraper\run_daily.bat`. Start in: `C:\dev\dispensaries\terpene-scraper`.
6. **Settings**: tick "Run task as soon as possible after a scheduled start is missed".
7. Test: right-click the task > Run, then check `run.log` and the updated `terpenes.xlsx`. Close the xlsx in Excel before a run, or the write will fail.

Command-line equivalent:

```bat
schtasks /Create /SC DAILY /ST 07:30 /TN "Terpene scraper" /TR "C:\dev\dispensaries\terpene-scraper\run_daily.bat"
```

## Maintenance

- Trulieve's GraphQL schema and MÜV's HTML markup can change without notice. If a site breaks, the other still runs and the summary shows `FAILED`.
- Each run makes roughly 10 requests per store, spaced 1-2 s apart.
- The MÜV store list is static (`muv_stores.py`, from muvfl.com/locations on 2026-11-25). Update it when stores open or close. The flower category id `flower-3485` is chain-wide.
