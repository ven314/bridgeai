from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "AI桥梁智能设计助手"
    VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # API配置
    API_V1_PREFIX: str = "/api"
    
    class Config:
        case_sensitive = True

settings = Settings()
