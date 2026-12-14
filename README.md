# Guild Wars 2 API Downloader (v2)

A desktop GUI application for discovering, filtering, and downloading public data from the official Guild Wars 2 API (`https://api.guildwars2.com/v2`) as structured JSON files. Version 2 builds on the original command-line downloader by adding a full Tkinter interface (`gui.py`) with granular endpoint selection, live logging, and safe mid-run cancellation, while keeping the core fetching engine in `script.py`.

> **Note:** Downloading all default data (English static + common endpoints) can take up to **30 minutes** due to API rate limits.

---

## Running the App

Launch the graphical interface by running `gui.py` (with `script.py` in the same directory):

```bash
python gui.py
```

On startup, the app automatically queries `/v2` to populate the live list of available endpoints. *(If you still prefer the terminal, `script.py` remains runnable directly from the command line using `--out`, `--lang`, and `--include-dynamic` flags.)*

---

## Endpoints Fetched & Default Settings

Rather than hardcoding every individual path, the downloader auto-discovers all endpoints exposed by `/v2` at startup and groups them by behavior.

| Category / Group | Endpoints Included | Ticked by Default? | Why It Is Ticked / Unticked by Default |
| :--- | :--- | :---: | :--- |
| **Static Data** *(Locale-Aware)* | All public, non-dynamic `/v2` endpoints flagged with `l` (plus nested `continents/{id}/floors` when `continents` is selected) | **Yes** | Core game reference data that rarely changes and is useful to store locally in your chosen language(s). |
| **Common Data** *(Language-Independent)* | All public, non-dynamic `/v2` endpoints without the `l` flag  | **Yes** | Universal data that does not change by language, so it is fetched once and saved in `common/`. |
| **Dynamic — Trading Post** | `commerce/*` | **No** | Live Trading Post listings and prices change constantly and go stale almost immediately. |
| **Dynamic — WvW Live Data** | `wvw/matches*`, `wvw/guilds*`, `wvw/timers*` | **No** | World vs. World match states and timers update frequently. |
| **Dynamic — Daily / Seasonal** | `achievements/daily*`, `events-state*`, `wizardsvault*` | **No** | Rotates daily or seasonally (`wizardsvault` is kept dynamic pending verification of whether past entries are retained or removed). |
| **Languages** | `en` (English), `de` (German), `es` (Spanish), `fr` (French), `zh` (Chinese) | **`en` only** | Each additional language multiplies the number of locale-aware requests and extends total download time. |

---

## Why Certain Endpoints Are Skipped

The downloader automatically filters out endpoints that cannot be bulk-fetched publicly or would not return useful standalone data. These never appear in the GUI list.

| Skipped Type | Matched By | Why It Isn't Fetched |
| :--- | :--- | :--- |
| **Authenticated / Account Data** | `a` flag, or paths starting with `account` or `characters` | Requires a personal API authentication key tied to a specific player account rather than public game data. |
| **ID-Dependent / Parameterized Paths** | Any path containing `:` | Requires a specific resource ID in the URL path to query, so it cannot be bulk-downloaded without supplying specific IDs first. |
| **Disabled Endpoints** | `d` flag | Temporarily disabled on the Guild Wars 2 API. |
| **Parent / Search-Only Endpoints** | `guild/search`, `recipes/search`, `home`, `mounts`, `pvp`, `homestead`, `emblem` | Either require a specific search term to return results, or act as parent endpoints whose underlying data is already covered by other endpoints. |

---

## GUI Features & How It Works

The interface in `gui.py` is divided into a configuration panel on the left, an interactive endpoint picker on the right, action controls in the middle, and a live log viewer at the bottom.

* **Output Folder:** Defaults to `gw2_data`, with a **Browse** button to pick any folder on your system.
* **Languages:** Checkboxes for English (`en`), German (`de`), Spanish (`es`), French (`fr`), and Chinese (`zh`), defaulting to English only.
* **Quick-Toggle Options:**
  * **Include Common Endpoints:** Ticks or unticks all language-independent endpoints at once.
  * **Include Dynamic Endpoints:** Ticks or unticks all dynamic endpoints at once and automatically scrolls the endpoint list to the bottom so you can review them.
* **Scrollable Endpoint List:** Displays every selectable endpoint grouped under **Static Data**, **Common Data**, and **Dynamic Data (Changes Often)** (tagged with its dynamic group name). Includes **Select All (Static)**, **Clear All**, and a live counter showing how many total and dynamic endpoints are ticked.
* **Pre-Flight Selection Validation:** Before starting, `check_selection()` verifies that your settings make sense—blocking the run if nothing would be downloaded (e.g., no endpoints ticked, or only language-specific endpoints ticked with no languages chosen) and prompting for confirmation if some ticked endpoints would be skipped.
* **Action Controls:**
  * **Start:** Creates the output directory and a timestamped log file (`download_log_YYYY-MM-DD_HH-MM-SS.txt`), clears the log box, and starts the download on a background thread so the window never freezes.
  * **Stop:** Signals the background worker to cancel cleanly without saving partial files.
  * **Open Log / Open Folder:** Enabled once a run finishes (or stops), opening the log file or output directory in your OS file explorer/viewer.
  * **Exit / Window Close:** Safely signals an active download to stop, waits briefly for the worker thread to exit, closes the log file, and shuts down cleanly.
* **Live Log Box & Thread-Safe Output:** Uses a `Queue` and `script.Tee` to send all output simultaneously to the log file and to the on-screen scrollable log (polled every 100ms), finishing with the total elapsed time (`HH:MM:SS`) and saved log path.

---

## How the Backend Script (`script.py`) Works

While `gui.py` handles user input and display, `script.py` does all the heavy lifting behind the scenes.

* **Auto-Discovery & Classification:** `list_endpoint()` fetches `/v2` and parses every exposed path alongside its API flags (`a`, `d`, `l`). `classify()` and `build_plan()` then sort each endpoint into `static`, `dynamic`, or `skip` so the app adapts automatically when ArenaNet adds or changes endpoints.
* **Persistent Session & Latest Schema:** Uses a single `requests.Session` configured with `X-Schema-Version: latest` to reuse connections and always pull the most current data format.
* **Rate Limiting & Retry Logic:** The GW2 API refills 5 tokens per second (300/min). `get()` enforces a 200ms delay between requests, respects HTTP `429` `Retry-After` headers (defaulting to 15 seconds), and retries network or `5xx` server errors up to 6 times using exponential backoff (`2 ** attempts`).
* **Clean Cancellation:** A shared `threading.Event` (`stop_event`) is checked before every HTTP request. Clicking **Stop** raises a `Cancelled` exception that immediately unwinds out of the current endpoint *before* writing to disk, guaranteeing no half-finished or corrupted JSON files are left behind.
* **Pagination with Chunked Fallback:** For list-based endpoints, `fetch_all()` first attempts standard pagination (`page_size=200`, looping through `X-Page-Total` and verifying the count against `X-Result-Total`). If an endpoint doesn't support pagination, it automatically falls back to fetching IDs in chunks of 200 (handling `206` partial responses and returning raw IDs if they cannot be expanded).
* **Resumable Downloads & Deep Fetching:** Before fetching an endpoint, `download()` checks if its `.json` file already exists and skips it if so—meaning interrupted runs can be resumed without redownloading completed endpoints. `run()` also handles special nested endpoints, automatically traversing `emblem/{sub}` under `common/` and `continents/{id}/floors` under each selected language folder.

---

## Output Structure

Downloaded data is organized inside your chosen output folder as follows:

```text
gw2_data/
├── download_log_YYYY-MM-DD_HH-MM-SS.txt   # Full run log and elapsed time
├── common/                                # Language-independent endpoints (e.g., emblem__layers.json)
├── en/                                    # English locale-aware endpoints (e.g., continents__1__floors.json)
└── <lang>/                                # Additional folders for any other selected languages
```

Forward slashes (`/`) in endpoint paths are replaced with double underscores (`__`) so each directory keeps a clean, flat file structure.

---

*Note: Requires Python 3 (with Tkinter, included in standard Python installations) and the `requests` library (`pip install requests`).*