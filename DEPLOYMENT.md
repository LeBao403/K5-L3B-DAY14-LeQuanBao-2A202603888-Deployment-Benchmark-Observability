# Deployment Information

## Public URL

https://agent-production-6d51532c.up.railway.app

## Platform

Railway. Project `day14-agent` gồm hai service: `agent` (build từ `06-lab-complete/Dockerfile`, chạy uvicorn với 2 worker) và `Redis` (image `redis:8.2`, có volume). Vùng `sfo`. Cấu hình build và health check nằm trong `06-lab-complete/railway.toml`.

Deploy từ thư mục `06-lab-complete/`:

```bash
railway up --service agent
```

## Test Commands

Đặt biến trước. `AGENT_API_KEY` là key đã đặt trên Railway, không ghi vào repo.

```bash
BASE=https://agent-production-6d51532c.up.railway.app
AGENT_API_KEY=YOUR_KEY
```

### Health và readiness

```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # 200
```

### API

```bash
# Không có key: 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'

# Có key: 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
```

### Kết quả chạy ngày 26/11/2026

| Lệnh | Mã trả về |
| --- | --- |
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` không có key | 401 |
| `POST /ask` sai key | 401 |
| `POST /ask` đúng key | 200 |
| `POST /ask` câu hỏi rỗng | 422 |
| Gọi liên tục quá 10 request trong một phút | 429 |

## Environment Variables Set

| Biến | Ghi chú |
| --- | --- |
| `PORT` | Railway tự cấp (log khởi động cho thấy 8080) |
| `AGENT_API_KEY` | Chuỗi ngẫu nhiên, chỉ đặt trên Railway |
| `REDIS_URL` | Tham chiếu `${{Redis.REDIS_URL}}`, mạng nội bộ |
| `ENVIRONMENT` | `production` |
| `LOG_LEVEL` | `INFO` |
| `RATE_LIMIT_PER_MINUTE` | `10` |
| `DAILY_BUDGET_USD` | `1.0` |
| `MONTHLY_BUDGET_USD` | `10.0` |

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
