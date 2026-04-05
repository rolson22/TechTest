from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_dsn: str = "postgresql+asyncpg://scraper:scraper@postgres:5432/scraperdb"
    redis_url: str = "redis://redis:6379/0"
    proxy_list_url: str = ""
    playwright_headless: bool = True
    log_level: str = "INFO"

    class Config:
        env_file = ".env"


settings = Settings()
