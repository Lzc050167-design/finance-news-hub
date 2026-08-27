from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_NAME: str = "Finance News Hub"
    SECRET_KEY: str = "replace_me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    MYSQL_HOST: str = "mysql"
    MYSQL_PORT: int = 3306
    MYSQL_DATABASE: str = "finance_news"
    MYSQL_USER: str = "finance_app"
    MYSQL_PASSWORD: str = "replace_me"
    MYSQL_ROOT_PASSWORD: str = "replace_me"

    REDIS_URL: str = ""

    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""

    WEB_SEARCH_PROVIDER: str = ""
    WEB_SEARCH_API_KEY: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://zcliu.click,https://zcliu.click"

    ADMIN_USERNAME: str = "admin"
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "replace_me"

    @property
    def database_url(self) -> str:
        return (
            f"mysql+aiomysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}"
            f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"
        )

    @property
    def database_url_sync(self) -> str:
        return (
            f"mysql+pymysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}"
            f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"
        )

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
    }


settings = Settings()
