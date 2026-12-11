# LWR Area Intel

A map, weekly news and timeline of what is being built in Lakewood Ranch, Lakewood Ranch Southeast and the Soleta / Myakka City corridor (Florida).

- `index.html` is the whole site.
- `data.json` holds the projects, neighborhoods, news feed and heat zones. Update it to change what the site shows; `index.html` keeps a built-in copy as a fallback.

Unofficial. Built from public records and news; map positions and planned routes are approximate.

## Updates

Scheduled Claude tasks (a daily same-day alert scan and a Saturday weekly brief) update the private Area Intel app, then publish here with `scripts/publish.py`: `page` rebuilds `index.html` and `favicon.svg` from the app's own page (dropping the parts marked private and switching it to read `data.json`), and `build` turns the app's data into `data.json`, `check` flags any personal wording (budget, "your", names) that must be rewritten before it goes public, and `finalize` refreshes the fallback copy in `index.html`. Each run commits and pushes to `main`, and GitHub Pages serves the new version.
