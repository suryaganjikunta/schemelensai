from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://schemeproof:change-me-locally@localhost:5432/schemeproof"


settings = Settings()
