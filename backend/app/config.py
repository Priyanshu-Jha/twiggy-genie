from pydantic_settings import BaseSettings, SettingsConfigDict


CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def get_city_coords(city: str) -> tuple[float, float]:
    return CITY_COORDINATES.get(city.strip().lower(), (12.9716, 77.5946))


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./twiggy.db"
    jwt_secret: str = "dev-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 72
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-2.5-flash"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
