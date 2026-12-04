from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    driver_name: str
    user_name: str
    database_password: str
    host: str
    port: str
    database: str
    secret_key: str
    algorithm: str
    access_token_expire_minutes: int

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    """
    model_config is a special class-level configuration variable provided by Pydantic Settings (specifically, Pydantic V2).
    It tells Pydantic how to load and validate configuration values for the Settings class.
    
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    It defines two configuration options:
        env_file=".env": Tells Pydantic to look for a file named .env and load environment variables from it.
        extra="ignore": If the .env file contains variables that aren't defined in your Settings class, 
        ignore them instead of raising an error.
    
    BaseSettings: Provides environment-variable loading functionality.
    SettingsConfigDict: Provides configuration options for your settings model.

    model_config is not an instance variable like user_name or database. It configures the behaviour of the entire class.

    Think of it this way:
    - Class attributes define what configuration values you need.
    - model_config defines how Pydantic should obtain and handle those values.
    """

settings = Settings()