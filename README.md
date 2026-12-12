# ConfConnect

A Python-powered local demo of the ConfConnect workspace shown in the attached recording. The app includes a conference dashboard, event creation and search, Paper Sentinel file checks, marketing credits, notifications, and a local help panel.

The login screen stores name and email profiles in PostgreSQL. Conference and Paper Sentinel demo data remain in the mounted local JSON store.

This is an independent local recreation of the visible screens, not an integration with or connection to `app.confconnects.com`. It uses no remote site code or assets.

## Start the app

Install Python 3.10 or later, then run:

- Windows PowerShell: `.\run_local.ps1`
- macOS/Linux: `sh run_local.sh`

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

For behavior, data, testing, and demo limitations, see [docs/APP_GUIDE.md](docs/APP_GUIDE.md).
