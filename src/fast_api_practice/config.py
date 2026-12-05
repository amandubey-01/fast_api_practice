from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    driver_name: str
    user_name: str
    database_password: SecretStr
    host: str
    port: int
    database: str
    secret_key: SecretStr
    algorithm: str
    access_token_expire_minutes: int = Field(gt=0)

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername=self.driver_name,
            username=self.user_name,
            password=self.database_password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.database,
        )


settings = Settings()
