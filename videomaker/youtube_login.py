"""Eenmalig inloggen bij YouTube. Draai: python youtube_login.py

Nodig: client_secret.json (OAuth-client 'Desktop app' uit Google Cloud) in deze map.
Kies in het Google-venster het NIEUWE kanaal voor de verhaalvideo's.
"""
from pathlib import Path

HIER = Path(__file__).resolve().parent
CLIENT = HIER / "client_secret.json"
TOKEN = HIER / "token_youtube.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]


def youtube_dienst():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    if not TOKEN.exists():
        raise RuntimeError("Niet ingelogd bij YouTube. Draai eerst: python youtube_login.py")
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def main():
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not CLIENT.exists():
        raise SystemExit(f"client_secret.json ontbreekt in {HIER}. Kopieer hem van je clipper-uploader.")
    creds = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json())
    kanaal = youtube_dienst().channels().list(part="snippet", mine=True).execute()
    namen = [k["snippet"]["title"] for k in kanaal.get("items", [])]
    print(f"Ingelogd. Video's gaan naar kanaal: {', '.join(namen) or '(geen kanaal gevonden)'}")
    print("Verkeerd kanaal? Verwijder token_youtube.json en draai dit opnieuw.")


if __name__ == "__main__":
    main()
