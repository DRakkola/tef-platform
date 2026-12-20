"""Refresh public French catalogue metadata. Opt into billable preview rendering explicitly."""

import argparse
import io
import json
import re
import time
from pathlib import Path

import httpx
import soundfile as sf

from app.core.config import settings
from app.modules.admin.listening_provider import GEMINI_API, generate_audio

ROOT = Path(__file__).resolve().parents[1] / "modules" / "admin" / "studio_assets"
FEATURED = {
    "fr-fr-advisor-1": "Camille",
    "fr-ca-podcaster-6": "Lucas",
    "fr-fr-tutor-12": "Inès",
    "fr-fr-podcaster-4": "Olivier",
    "fr-ca-commercial-3": "Marianne",
    "fr-ca-csagent-5": "Laurent",
}
SAMPLE = "Bonjour, je vous appelle pour confirmer notre rendez-vous de jeudi à quinze heures."


def catalogue(client: httpx.Client) -> list[dict]:
    voices = []
    for code, accent in [("fr-FR", "Paris"), ("fr-CA", "Montréal")]:
        query = {"language_code": code, "page_size": "500", "type": "prebuilt"}
        while True:
            page = client.get(f"{GEMINI_API}/voices", params=query).raise_for_status().json()
            for item in page.get("voices", []):
                key = item["id"]
                if not re.fullmatch(r"fr-(?:fr|ca)-[a-z0-9-]+", key):
                    continue
                description = item.get("description", "").lower()
                age = re.search(r"(\d+)-year-old", description)
                traits = {
                    "warm": "Chaleureuse",
                    "clear": "Claire",
                    "energetic": "Énergique",
                    "precise": "Précise",
                    "comforting": "Douce",
                    "professional": "Professionnelle",
                    "laid-back": "Détendue",
                    "approachable": "Accueillante",
                }
                voices.append(
                    {
                        "id": key,
                        "name": FEATURED.get(key, item["display_name"]),
                        "accent": accent,
                        "age": int(age[1]) if age else None,
                        "gender": item["gender"],
                        "pitch": item["pitch"],
                        "tone": next((v for k, v in traits.items() if k in description), None),
                        "featured": key in FEATURED,
                    }
                )
            if not page.get("next_page_token"):
                break
            query["page_token"] = page["next_page_token"]
    if not set(FEATURED).issubset({v["id"] for v in voices}):
        raise ValueError("Review the featured selection before updating the catalogue")
    return sorted(voices, key=lambda v: list(FEATURED).index(v["id"]) if v["featured"] else 100)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", choices=["featured", "all"])
    args = parser.parse_args()
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        parser.error("GEMINI_API_KEY is required to refresh the voice catalogue")
    ROOT.mkdir(exist_ok=True)
    with httpx.Client(headers={"x-goog-api-key": api_key}, timeout=60) as client:
        voices = catalogue(client)
        (ROOT / "voices.json").write_text(
            json.dumps(voices, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8"
        )
        for entry in voices:
            path = ROOT / (entry["id"] + ".mp3")
            if (
                not args.samples
                or path.exists()
                or (args.samples == "featured" and not entry["featured"])
            ):
                continue
            data = generate_audio(
                client,
                {
                    "model": settings.GEMINI_TTS_MODEL,
                    "transcript": SAMPLE,
                    "style": "Français naturel, ton neutre.",
                },
                entry["id"],
                deadline=time.monotonic() + 120,
            )
            values, rate = sf.read(io.BytesIO(data))
            sf.write(path, values, rate)
            print(path.name)


if __name__ == "__main__":
    main()
