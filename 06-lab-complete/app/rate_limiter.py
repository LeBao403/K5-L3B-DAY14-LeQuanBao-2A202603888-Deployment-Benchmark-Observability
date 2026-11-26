"""
Rate limiting (tiêu chí 7) — sliding window 60 giây bằng Redis sorted set.

Mỗi request được lưu là một phần tử, điểm số (score) là thời điểm gọi.
State nằm trong Redis nên mọi worker / instance dùng chung và còn sau khi restart.
"""
import hashlib
import math
import time
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60

# Chạy trong Redis dưới dạng Lua script: cả 4 bước diễn ra liền một mạch.
# Nếu gọi rời từng lệnh, hai worker có thể cùng đếm thấy còn chỗ rồi cùng cho qua.
# Trả về 0 nếu được phép, ngược lại trả số giây phải chờ.
_SLIDING_WINDOW = r.register_script("""
local now    = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit  = tonumber(ARGV[3])

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)

if redis.call('ZCARD', KEYS[1]) >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  if oldest[2] == nil then return window end
  return math.max(1, math.ceil(tonumber(oldest[2]) + window - now))
end

redis.call('ZADD', KEYS[1], now, ARGV[4])
redis.call('EXPIRE', KEYS[1], window)
return 0
""")


def check_rate_limit(key: str) -> None:
    """Raise 429 khi key đã dùng hết RATE_LIMIT_PER_MINUTE trong 60 giây gần nhất."""
    # Chỉ lưu mã băm, không để API key thật nằm trong Redis.
    redis_key = "ratelimit:" + hashlib.sha256(key.encode()).hexdigest()[:16]
    now = time.time()
    wait = _SLIDING_WINDOW(
        keys=[redis_key],
        # uuid giúp hai request cùng thời điểm vẫn là hai phần tử khác nhau
        args=[now, WINDOW_SECONDS, settings.rate_limit_per_minute, f"{now}:{uuid.uuid4().hex}"],
    )
    if wait:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {settings.rate_limit_per_minute} requests per minute",
            headers={"Retry-After": str(math.ceil(float(wait)))},
        )
