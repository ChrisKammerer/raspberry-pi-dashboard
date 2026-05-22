import requests

from backend.src.api_fetchers.base_fetcher import BaseFetcher
from backend.src.db_utils import upsert_cache
from datetime import datetime, timedelta
from backend.config import TIMEZONE_OFFSET

class SportsFetcher(BaseFetcher):
    CACHE_TTL_MINUTES = 20
    TEAM_ID = "16" # Cubs

    
    def __init__(self) -> None:
        super().__init__()

    def get_events(self) -> None:
        self.init_db()
        date = datetime.now().strftime('%Y%m%d')
        response = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard?dates={date}").json()
        event = [event for event in response["events"] for competitor in event["competitions"][0]["competitors"] if competitor["id"] == self.TEAM_ID]
        standings = requests.get("https://site.api.espn.com/apis/v2/sports/baseball/mlb/standings").json()
        data = {
            "status": "No game today",
            "score": "",
            "time": "",
            "home_record": "",
            "away_record": "",
        }
        if event:
            data["status"] = event[0]["shortName"]
            data["score"] = f"{event[0]['competitions'][0]['competitors'][1]['score']} - {event[0]['competitions'][0]['competitors'][0]['score']}"
            
            raw_time = event[0]["date"]
            display_time = datetime.fromisoformat(raw_time[:-1]) + timedelta(hours=TIMEZONE_OFFSET)
            data["time"] = display_time.strftime("%I:%M %p")


            home_team_id = event[0]['competitions'][0]['competitors'][0]['id']
            away_team_id = event[0]['competitions'][0]['competitors'][1]['id']

            home_team_data = None
            for division in standings["children"]:
                home_team_data = next((team for team in division["standings"]["entries"] if team["team"]["id"] == home_team_id), None)
                if home_team_data:
                    break
            
            away_team_data = None
            for division in standings["children"]:
                away_team_data = next((team for team in division["standings"]["entries"] if team["team"]["id"] == away_team_id), None)
                if away_team_data:
                    break

            home_team_wins = next((value for value in home_team_data["stats"] if value["name"] == "wins"), {"value": 0})["value"]
            home_team_losses = next((value for value in home_team_data["stats"] if value["name"] == "losses"), {"value": 0})["value"]
            away_team_wins = next((value for value in away_team_data["stats"] if value["name"] == "wins"), {"value": 0})["value"]
            away_team_losses = next((value for value in away_team_data["stats"] if value["name"] == "losses"), {"value": 0})["value"]
            
            data["home_record"] = f"{home_team_wins}-{home_team_losses}"
            data["away_record"] = f"{away_team_wins}-{away_team_losses}"


        updated_at = self.now_utc()
        expires_at = self.expires_at(self.CACHE_TTL_MINUTES)

        upsert_cache("game-score", data, updated_at, expires_at)


def main() -> None:
    SportsFetcher().get_events()    
