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
    database_port: int = 5432
    database: str
    secret_key: SecretStr
    algorithm: str
    access_token_expire_minutes: int = Field(gt=0)

    sslmode: str | None = None

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername=self.driver_name,
            username=self.user_name,
            password=self.database_password.get_secret_value(),
            host=self.host,
            port=self.database_port,
            database=self.database,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )


settings = Settings()
