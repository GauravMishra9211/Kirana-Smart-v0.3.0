from pathlib import Path
from typing import Literal
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    shop_name: str = 'Kirana Smart'
    database_url: str = f'sqlite:///{(ROOT / "data" / "shop.db").as_posix()}'
    app_env: Literal['development', 'production'] = 'development'
    photo_storage: Literal['local', 'azure'] = 'local'
    azure_storage_account_url: str | None = None
    azure_storage_container: str = 'product-photos'
    azure_managed_identity_client_id: str | None = None
    model_config = SettingsConfigDict(env_file=ROOT / '.env', extra='ignore')

    @model_validator(mode='after')
    def validate_production_settings(self):
        if self.app_env == 'production':
            if not self.database_url.startswith('postgresql+psycopg://'):
                raise ValueError('Production requires a PostgreSQL DATABASE_URL using psycopg')
            if self.photo_storage != 'azure':
                raise ValueError('Production requires PHOTO_STORAGE=azure')
            if not self.azure_storage_account_url or not self.azure_storage_account_url.startswith('https://'):
                raise ValueError('Production requires an HTTPS AZURE_STORAGE_ACCOUNT_URL')
            if not self.azure_storage_container:
                raise ValueError('Production requires AZURE_STORAGE_CONTAINER')
        return self

settings = Settings()
