"""
Config — 12-Factor: mọi cấu hình đọc từ biến môi trường.

Danh sách biến và giá trị mẫu nằm trong .env.example.
"""
import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    """Biến không đặt hoặc để trống đều dùng giá trị mặc định."""
    return os.getenv(name) or default


@dataclass(frozen=True)
class Settings:
    # default_factory: đọc env lúc tạo object. Giá trị sai kiểu (vd PORT=abc)
    # làm app dừng ngay khi khởi động, dễ phát hiện hơn lỗi lúc đang chạy.
    port: int = field(default_factory=lambda: int(_env("PORT", "8000")))
    environment: str = field(default_factory=lambda: _env("ENVIRONMENT", "development"))
    log_level: str = field(default_factory=lambda: _env("LOG_LEVEL", "INFO").upper())

    # Không có giá trị mặc định cho secret: để trống thì /ask từ chối mọi request.
    agent_api_key: str = field(default_factory=lambda: _env("AGENT_API_KEY", ""))

    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", "redis://localhost:6379/0"))
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(_env("RATE_LIMIT_PER_MINUTE", "10")))
    daily_budget_usd: float = field(
        default_factory=lambda: float(_env("DAILY_BUDGET_USD", "1.0")))
    monthly_budget_usd: float = field(
        default_factory=lambda: float(_env("MONTHLY_BUDGET_USD", "10.0")))


settings = Settings()
