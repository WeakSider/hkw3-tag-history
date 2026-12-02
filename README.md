# Tag History – HKW3

Mobile-first web app to find the **latest name of any cable / tag**, old or current, from the
engineering database tag-change export (`AD_Histórico cambios TAG`).

- Static site in `public/` (vanilla JS, no build step), hosted on Vercel.
- Works offline after the first visit (service worker) and can be installed to the home screen.
- Tag data is **encrypted** (`public/data.bin`, AES-256-GCM, key from PBKDF2-SHA256). Users enter the
  site passcode once per device. Without it, the file is unreadable.

## Update the data (new DB export)

```bash
pip install pandas openpyxl cryptography
python tools/build_site.py --export historic_tags.xlsx --passcode "XXXX-XXXX"
git add public && git commit -m "Data update" && git push      # Vercel redeploys automatically
```

Phones pick up the new data the next time the app is opened with signal and show
"Data updated to <date>".

- The same script also bumps the service-worker version, so app changes reach phones.
- `tools/build_tag_history.py` builds the Excel workbook (`Tag_History.xlsx`) from the same export.
- Never commit the raw `.xlsx`, `tag_history.json` or the passcode (see `.gitignore`).

## Change the passcode

Run `build_site.py` with a new `--passcode` and push. Every device then asks once for the new passcode.

## Search rules

- Case, spaces, `-` and `_` are ignored: `10cbe01 w8001` = `10CBE01-W8001`.
- **Smart**: exact first, partial added when there are few exact hits.
- **Exact**: whole tag only.
- **Contains**: any part, minimum 3 characters.
- Old tags are stored newest → oldest in the export; the app shows them latest on top (phone) or oldest → latest (desktop).
- A red box means the same name belonged to more than one object.

## Files

| Path | Purpose |
|---|---|
| `public/index.html`, `app.js`, `app.css` | App |
| `public/sw.js` | Offline cache (shell cache-first, data cached + refreshed) |
| `public/data.bin` | Encrypted tag data |
| `public/manifest.webmanifest`, `icons/` | Install / home-screen icon |
| `vercel.json` | Output dir, security headers, no-index |
| `tools/` | Python build scripts |
