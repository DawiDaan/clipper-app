"""Eenmalig inloggen bij YouTube. Draai: python youtube_login.py

Nodig: client_secret.json (OAuth-client 'Desktop app' uit Google Cloud) in deze map.
Kies in het Google-venster het kanaal voor de verhaalvideo's en vink alles aan.
"""
from pathlib import Path

HIER = Path(__file__).resolve().parent
CLIENT = HIER / "client_secret.json"
TOKEN = HIER / "token_youtube.json"
EXTRA = "https://www.googleapis.com/auth/youtube.force-ssl"  # playlist + reacties
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly", EXTRA]


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    if not TOKEN.exists():
        raise RuntimeError("Niet ingelogd bij YouTube. Draai eerst: python youtube_login.py")
    creds = Credentials.from_authorized_user_file(str(TOKEN))
    if not creds.valid:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
    return creds


def youtube_dienst():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=_creds())


def heeft_extra():
    """True als de login ook playlist/reacties mag (nieuwe login sinds deze versie)."""
    try:
        return EXTRA in (_creds().scopes or [])
    except Exception:
        return False


def main():
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not CLIENT.exists():
        raise SystemExit(f"client_secret.json ontbreekt in {HIER}.")
    creds = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json())
    kanaal = youtube_dienst().channels().list(part="snippet", mine=True).execute()
    namen = [k["snippet"]["title"] for k in kanaal.get("items", [])]
    print(f"Ingelogd. Video's gaan naar kanaal: {', '.join(namen) or '(geen kanaal gevonden)'}")
    print("Playlist en reacties: " + ("aan" if heeft_extra() else "UIT (vink alles aan en log opnieuw in)"))


if __name__ == "__main__":
    main()
