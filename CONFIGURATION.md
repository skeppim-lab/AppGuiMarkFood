# Configuration

The application runs with its defaults. Create `config.py` from the template and set only the variables you need.

## Before the first start

1. Install Python 3.11 or later and, for OCR, Tesseract with Spanish and English.
2. Install the packages with `python -m pip install --require-hashes -r requirements-lock.txt`.
3. Copy the template: `Copy-Item config.example.py config.py`.
4. Optionally, copy `.env.example` to `.env` and replace the placeholders of the lines you uncomment.

## Variables

| Variable | Default | Use |
| --- | --- | --- |
| `GUIMARKFOOD_DATA` | `data/` in the project | Folder for the database and uploads |
| `GUIMARKFOOD_DATABASE` | `guimarkfood.sqlite3` in the data folder | SQLite file |
| `TESSERACT_EXE` | `tesseract` in `PATH` | Tesseract executable |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Listening address |
| `GUIMARKFOOD_TRUSTED_HOSTS` | Empty | Extra names or IPs, separated by commas, through which the application may be opened |
| `GUIMARKFOOD_SECRET` | Random on each start | Session signing key |
| `FLASK_DEBUG` | Off | `1` enables the debugger; development only, and refused unless `HOST` is local |
| `SMTP_HOST`, `ALERT_EMAIL_TO` | Empty | Server and recipient; both are needed to enable email |
| `SMTP_PORT` | `587` | STARTTLS port |
| `SMTP_USER`, `SMTP_PASSWORD` | Empty | SMTP credentials; the server certificate is verified |
| `SMTP_FROM` | `SMTP_USER` | Sender |

`GUIMARKFOOD_DATA` and `TESSERACT_EXE` are read by `config.py`; a `config.py` copied from an older template may use other names.

## Loading `.env` in PowerShell

The application does not load `.env` automatically. Run this in the same window before `python app.py`:

```powershell
Get-Content .env | Where-Object { $_ -match '^\s*[^#\s][^=]*=' } | ForEach-Object {
    $name, $value = $_ -split '=', 2
    Set-Item "Env:$($name.Trim())" $value.Trim()
}
```

The variables last until the window is closed.

## Credentials

- **SMTP:** the only external credentials. Ask your email provider for an *app password* limited to sending mail; do not use your main password. Email is optional.
- **Session key:** not required. To set one, generate it with `python -c "import secrets; print(secrets.token_hex(32))"`.

Keep credentials in a password manager and in environment variables or `.env`, which Git ignores. Never put them in the code, in `config.example.py` or in `.env.example`.

## Permissions and external services

- Runs as a normal user. Do not run it as administrator.
- Writes only to its data folder and starts only the local Tesseract program.
- Needs no external service. It connects to the network only to send alert email, if configured.

## Use from another device

By default only this computer can open the application. **There is no login: anyone who can reach it can read and change all data.** Only on a trusted private network, set `HOST=0.0.0.0` and `GUIMARKFOOD_TRUSTED_HOSTS` to the IP or name of this computer. Traffic is not encrypted. Never forward the port on the router or expose it to the internet.

## Never share

`config.py`, `.env`, the `data/` folder and its backups, uploaded recipes, logs and screenshots with supplier, price or sales information.
