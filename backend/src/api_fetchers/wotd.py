import requests

from backend.src.api_fetchers.base_fetcher import BaseFetcher
from backend.src.db_utils import upsert_cache

class WOTDFetcher(BaseFetcher):
    BASE_URL = "https://api.wordnik.com/v4/words.json/wordOfTheDay"
    CACHE_TTL_MINUTES = 720
    
    def __init__(self) -> None:
        super().__init__()
        self.api_key = self.get_env("WOTD_API_KEY", required=True)

    def update_wotd(self) -> None:
        self.init_db()

        params = {"api_key": self.api_key}
        response = requests.get(self.BASE_URL, params=params).json()

        data = {
            "word": response.get("word", ""),
            "definition": response.get("definitions", [{}])[0].get("text", ""),
            "part_of_speech": response.get("definitions", [{}])[0].get("partOfSpeech", ""),
            "example": response.get("examples", [{}])[0].get("text", ""),
            "example_source": response.get("examples", [{}])[0].get("title", ""),
        }

        updated_at = self.now_utc()
        expires_at = self.expires_at(self.CACHE_TTL_MINUTES)

        upsert_cache("wotd", data, updated_at, expires_at)

def main() -> None:
    WOTDFetcher().update_wotd()
