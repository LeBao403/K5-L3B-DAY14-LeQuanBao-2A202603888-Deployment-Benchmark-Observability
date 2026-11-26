# Day 14 Lab - Mission Answers

Môi trường chạy: Ubuntu 24.04 trên WSL2, Python 3.12.3, Docker 29.9.3. Ngày chạy: 26/11/2026. API key và token đã được che.

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns trong `develop/app.py`

1. Dòng 17: API key viết thẳng trong code. Push lên GitHub là lộ.
2. Dòng 18: chuỗi kết nối database có cả mật khẩu trong code.
3. Dòng 21-22: `DEBUG` và `MAX_TOKENS` cố định, muốn đổi phải sửa code.
4. Dòng 33 và 38: dùng `print()`, log không có mức độ, thời gian hay cấu trúc.
5. Dòng 34: in API key ra log.
6. Không có `/health`, nên nền tảng không biết app còn sống không (gọi thử trả 404).
7. Dòng 51: `host="localhost"`. Khi chạy, tiến trình chỉ nghe ở `127.0.0.1:8000`, từ ngoài container không vào được.
8. Dòng 52: cổng cố định 8000, không đọc biến `PORT` mà nền tảng cấp.
9. Dòng 53: `reload=True` bật chế độ phát triển.
10. Không có `lifespan` để dọn tài nguyên và không có cờ readiness. Việc tắt êm chỉ dựa vào mặc định của uvicorn.

### Exercise 1.2: Chạy bản develop

```
$ curl -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}

$ curl -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"Hello"}'
HTTP/1.1 422 Unprocessable Entity
{"detail":[{"type":"missing","loc":["query","question"],"msg":"Field required","input":null}]}

$ curl -i http://localhost:8000/health
HTTP/1.1 404 Not Found
```

Log của server cho thấy lỗi lộ secret:

```
[DEBUG] Got question: Hello
[DEBUG] Using key: sk-***
```

App chạy được nhưng chưa dùng cho production được. Bản này nhận `question` trên URL, nên gửi JSON bị 422.

### Exercise 1.3: So sánh develop và production

Kết quả gọi bản production:

```
GET  /health   200  {"status":"ok","uptime_seconds":0.6,"version":"1.0.0","environment":"development",...}
GET  /ready    200  {"ready":true}
GET  /metrics  200  {"uptime_seconds":0.6,"environment":"development","version":"1.0.0"}
POST /ask      200  {"question":"Hello","answer":"...","model":"gpt-4o-mini"}
POST /ask {}   422  {"detail":"question field is required"}
kill -TERM          exit code 0
```

| Feature | Develop | Production | Vì sao quan trọng |
| --- | --- | --- | --- |
| Config | Hằng số trong code | `config.py` đọc `os.getenv` | Cùng một code chạy được ở nhiều môi trường |
| Secret | Viết trong code, in ra log | Đọc từ env, thiếu `AGENT_API_KEY` ở production thì dừng ngay | Không lộ qua git hay log; lỗi cấu hình thấy lúc khởi động |
| Host và port | `localhost`, 8000 | `0.0.0.0`, đọc `PORT` | Container và nền tảng cloud gọi vào được |
| Health check | Không có | `GET /health` | Nền tảng biết khi nào cần restart |
| Readiness | Không có | `GET /ready`, 503 khi chưa sẵn sàng | Load balancer chỉ gửi traffic khi app nhận được |
| Logging | `print()` | `logging` với format dạng JSON, không ghi secret | Lọc và tìm được trong hệ thống log |
| Shutdown | Mặc định của uvicorn | `lifespan` và handler SIGTERM | Có chỗ đóng kết nối, request đang chạy không bị cắt |
| Reload | Luôn bật | Chỉ bật khi `DEBUG=true` | Tránh tự nạp lại code trên production |
| CORS | Không cấu hình | Đọc `ALLOWED_ORIGINS` | Giới hạn được nguồn gọi từ trình duyệt (mặc định vẫn là `*`) |

Một lỗi develop mà production đã sửa: `develop/app.py` dòng 17 viết thẳng key, còn `production/config.py` dòng 27 đọc `os.getenv("OPENAI_API_KEY", "")`.

Chỗ bản production vẫn còn thiếu sót:

- Khi không đặt `OPENAI_API_KEY`, không dòng log INFO nào của app hiện ra. `config.py` dòng 45 gọi `logging.warning` lúc import, trước `logging.basicConfig` ở `app.py` dòng 28, nên cấu hình log sau đó không còn tác dụng. Đặt một giá trị giả cho biến này thì log hiện lại.
- Khi log hiện, 3 trong 8 dòng bắt đầu bằng `{` không phải JSON hợp lệ, vì chuỗi `json.dumps` bị nhét vào trong chuỗi `msg`:

```
{"time":"...","level":"INFO","msg":"{"event": "startup", "app": "AI Agent", ...}"}
```

- Code không gọi `load_dotenv`, nên file `.env` không được nạp khi chạy `python app.py`.

## Part 2: Docker

### Exercise 2.1: Câu hỏi về Dockerfile

1. Base image: `python:3.11`, bản đầy đủ của Python.
2. Working directory: `/app`. Các lệnh `COPY` và `CMD` sau đó tính từ thư mục này.
3. `COPY requirements.txt` đứng trước để tận dụng layer cache. Khi chỉ code đổi, Docker dùng lại layer `pip install` và không cài lại thư viện.
4. `CMD` là lệnh mặc định, bị thay nếu truyền lệnh khác sau tên image. `ENTRYPOINT` là chương trình cố định của container; tham số truyền thêm được nối vào sau nó.

### Exercise 2.2: Build và chạy bản develop

Build từ gốc repo, mất khoảng 2 phút (lần đầu).

```
$ docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
$ docker run --rm -d -p 8000:8000 --name p2dev my-agent:develop
$ curl -i -X POST "http://localhost:8000/ask?question=Docker"
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
$ curl -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":0.4,"container":true}
$ docker exec p2dev id
uid=0(root) gid=0(root) groups=0(root)
```

### Exercise 2.3: So sánh kích thước image

```
$ docker images my-agent
IMAGE               ID             DISK USAGE   CONTENT SIZE
my-agent:advanced   d33c33fbfe2b        240MB         57.4MB
my-agent:develop    bddb9b7d759d       1.67GB          426MB
```

- Develop: 1670 MB (1.667.780.239 byte)
- Production: 240 MB (239.815.241 byte)
- Difference: giảm 85,6% theo disk usage (theo content size là 86,5%)

Stage 1 (`builder`) dùng `python:3.11-slim`, cài `gcc`, `libpq-dev` rồi `pip install --user`. Stage 2 (`runtime`) bắt đầu từ một `python:3.11-slim` sạch, tạo user `appuser`, chỉ copy `/root/.local` và code, thêm `HEALTHCHECK`.

Image nhỏ hơn vì hai lý do. Phần lớn chênh lệch đến từ việc đổi base image đầy đủ sang `slim`. Multi-stage giữ compiler và gói build ở stage 1 nên chúng không vào image cuối. Container production cũng chạy bằng user thường (`uid=999(appuser)`) thay vì root.

### Exercise 2.4: Docker Compose stack

```
Client
  |  :80
  v
nginx (nginx:alpine)
  |  http://agent:8000      mạng "internal"
  v
agent (FastAPI) ---- redis:6379     (redis:7-alpine, volume redis_data)
                \--- qdrant:6333    (qdrant/qdrant:v1.9.0, volume qdrant_data)
```

Bốn service được bật: `agent`, `redis`, `qdrant`, `nginx`. Agent chỉ khởi động sau khi Redis và Qdrant healthy. Chỉ Nginx mở cổng ra ngoài. Các service gọi nhau bằng tên qua DNS của Docker.

Hai điểm đáng chú ý: agent được truyền `REDIS_URL` và `QDRANT_URL` nhưng `main.py` chưa dùng tới; file compose ghi chú "2 replicas" nhưng thực tế chỉ chạy 1 agent. Cổng 443 được map trong khi `nginx.conf` chỉ nghe cổng 80.

```
$ docker compose -p k5-day14-docker ps
SERVICE   IMAGE                   STATUS
agent     k5-day14-docker-agent   Up 20 seconds (healthy)
nginx     nginx:alpine            Up 20 seconds
qdrant    qdrant/qdrant:v1.9.0    Up 31 seconds (healthy)
redis     redis:7-alpine          Up 31 seconds (healthy)

$ curl -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx
{"status":"ok","uptime_seconds":19.3,"version":"2.0.0",...}

$ curl -i -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question":"Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
{"answer":"Đây là câu trả lời từ AI agent (mock). ..."}
```

Gửi 60 request song song qua Nginx: 21 request trả 200, 39 request trả 429. Đó là giới hạn của Nginx (10 request/giây mỗi IP, burst 20).

## Part 3: Cloud Deployment

### Exercise 3.1: Deploy agent Part 6

- Nền tảng: Railway, gồm service `agent` và `Redis`
- URL: https://agent-production-6d51532c.up.railway.app
- Kết quả 4 lệnh tự kiểm: `/health` 200, `/ready` 200, `/ask` không key 401, có key 200 (chi tiết trong `DEPLOYMENT.md`)
- Ảnh: `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

### Exercise 3.2: So sánh `railway.toml` và `render.yaml`

Hai file đang so là hai file trong `06-lab-complete/`.

| Điểm | `railway.toml` | `render.yaml` |
| --- | --- | --- |
| Định dạng | TOML | YAML |
| Phạm vi | Cách build và chạy một service | Cả hạ tầng: web service và Key Value (Redis) |
| Build | `builder = "DOCKERFILE"` | `runtime: docker`, `rootDir: 06-lab-complete` |
| Health check | `healthcheckPath = "/health"` | `healthCheckPath: /health` |
| Biến môi trường | Đặt ngoài file, qua dashboard hoặc CLI | Khai trong `envVars` |
| Secret | Không có trong file | `generateValue: true` cho `AGENT_API_KEY` |
| Redis | Tạo riêng trong project rồi gán `REDIS_URL` | `fromService` tự lấy connection string |
| Khởi động lại | `restartPolicyType = "ON_FAILURE"` | Nền tảng tự quản lý |
| Vùng và gói | Chọn trên dashboard | `region: singapore`, `plan: free` |

Khác nhau chủ yếu vì Render Blueprint mô tả nhiều tài nguyên và quan hệ giữa chúng trong một file, còn `railway.toml` chỉ cấu hình việc build và deploy của một service, phần tài nguyên còn lại nằm trên project Railway. `render.yaml` ở đây chưa được deploy thử.

### Exercise 3.3: Pipeline Cloud Run

`cloudbuild.yaml` chạy bốn bước nối tiếp nhờ `waitFor`: `test` (cài thư viện, chạy pytest), `build` (build image, gắn tag theo commit và `latest`, dùng image cũ làm cache), `push` (đẩy image lên Container Registry), `deploy` (đưa image lên Cloud Run ở `asia-southeast1`, 1 đến 10 instance, lấy `OPENAI_API_KEY` từ Secret Manager). Test fail thì các bước sau không chạy. `service.yaml` khai báo service: tối đa 80 request đồng thời mỗi instance, secret lấy qua `secretKeyRef`, liveness probe gọi `/health` và startup probe gọi `/ready`. Trong repo không có thư mục `tests/` đi kèm, nên muốn chạy thật phải bổ sung test cho bước đầu.

## Part 4: API Security

### Exercise 4.1: API key

- Key được kiểm trong hàm `verify_api_key` (`develop/app.py` dòng 39-54), gắn vào `/ask` bằng `Depends` ở dòng 70.
- Thiếu key trả 401. Sai key trả 403.
- Đổi key: đặt giá trị mới cho biến `AGENT_API_KEY` rồi khởi động lại. Muốn không gián đoạn thì cho server chấp nhận cả key cũ lẫn key mới trong thời gian chuyển đổi.

```
$ curl -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"Hello"}'
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

$ curl -i ... -H "X-API-Key: wrong"
HTTP/1.1 403 Forbidden
{"detail":"Invalid API key."}

$ curl -i ... -H "X-API-Key: ***"
HTTP/1.1 200 OK
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). ..."}
```

### Exercise 4.2: JWT

Client gửi username và password tới `POST /auth/token`. Server trả token ký bằng HS256, chứa `sub`, `role`, `iat`, `exp` (hạn 60 phút). Các request sau gửi `Authorization: Bearer <token>`; server kiểm chữ ký và hạn dùng mà không cần tra database. Phần payload ai cũng đọc được, nên không đặt secret trong đó.

```
payload: {'sub': 'student', 'role': 'user', 'iat': 1795679867, 'exp': 1795683467}

POST /ask không token          401  {"detail":"Authentication required. ..."}
POST /ask token sai            403  {"detail":"Invalid token."}
POST /auth/token sai mật khẩu  401  {"detail":"Invalid credentials"}

$ curl -i -X POST http://localhost:8000/ask -H "Authorization: Bearer ***" -d '{"question":"Test 1"}'
HTTP/1.1 200 OK
{"question":"Test 1","answer":"Agent đang hoạt động tốt! (mock response) ...","usage":{"requests_remaining":9,"budget_remaining_usd":1.6e-05}}
```

### Exercise 4.3: Rate limiting

- Thuật toán: sliding window trong 60 giây. Code lưu thời điểm của từng request trong một `deque` cho mỗi user và bỏ các mốc đã quá 60 giây.
- Giới hạn: user 10 request/phút, admin 100 request/phút.
- Admin không được bỏ qua giới hạn, mà dùng bộ giới hạn riêng cao hơn: `app.py` dòng 141 chọn `rate_limiter_admin` khi `role == "admin"`. Thử 20 request liên tiếp bằng `teacher`: cả 20 trả 200.

Vòng lặp 20 request bằng `student`: request 1 đến 10 trả 200, request 11 đến 20 trả 429.

```
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795679929
retry-after: 59
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Bộ đếm nằm trong RAM, nên khi chạy nhiều instance mỗi instance đếm riêng và restart là mất.

### Exercise 4.4: Cost guard

Code mẫu hoạt động thế này: trước khi gọi LLM, `check_budget` so chi phí trong ngày của user với 1 USD (vượt thì 402) và tổng toàn hệ thống với 10 USD (vượt thì 503). Sau khi gọi, `record_usage` cộng token vào bản ghi của user. Sau 10 request, `/me/usage` cho thấy:

```
{"user_id":"student","requests":10,"input_tokens":40,"output_tokens":292,"cost_usd":0.000181,"budget_usd":1.0,"budget_remaining_usd":0.999819}
```

Trong response của `/ask`, trường `budget_remaining_usd` thực ra là số đã tiêu (`app.py` dòng 160 trả `usage.total_cost_usd`).

Đề yêu cầu 10 USD mỗi user mỗi tháng, lưu trong Redis. Cách làm:

1. Key theo user và tháng: `budget:{user_id}:{YYYY-MM}`. Sang tháng mới là key mới, tự reset.
2. Trước khi gọi LLM, đọc số đã tiêu; nếu cộng chi phí ước tính vượt 10 thì trả 402.
3. Sau khi gọi, cộng chi phí thật bằng `INCRBYFLOAT` và đặt `EXPIRE` khoảng 32 ngày.

```python
def check_budget(user_id: str, estimated_cost: float) -> bool:
    key = f"budget:{user_id}:{datetime.now(timezone.utc):%Y-%m}"
    if float(r.get(key) or 0) + estimated_cost > 10:
        return False
    r.incrbyfloat(key, estimated_cost)
    r.expire(key, 32 * 24 * 3600)
    return True
```

Đoạn trên là phác thảo, chưa chạy. Nó còn một khe hở: hai request đồng thời có thể cùng đọc số cũ rồi cùng được cho qua. Muốn chặt chẽ thì gộp bước đọc và cộng vào một Lua script trong Redis.

Cần cả hai lớp vì rate limit chặn tốc độ gọi, còn cost guard chặn tổng tiền. Gọi đều dưới giới hạn tốc độ trong nhiều ngày vẫn có thể tiêu hết ngân sách.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health và readiness

```
$ curl -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":0.6,"version":"1.0.0","environment":"development",...,"checks":{"memory":{"status":"ok","used_percent":5.7}}}

$ curl -i http://localhost:8000/ready
HTTP/1.1 200 OK
{"ready":true,"in_flight_requests":1}
```

`/health` (liveness) cho biết process còn sống; fail thì nền tảng restart container. `/ready` (readiness) cho biết instance nhận request được chưa; fail (503) thì load balancer ngừng gửi traffic nhưng không restart.

### Exercise 5.2: Graceful shutdown

Gửi 2 request song song (mock trễ 3 giây mỗi request), sau 0,5 giây gửi SIGTERM:

```
kill -TERM at 14:58:03.670
new request after SIGTERM -> 000   (không kết nối được)
request 1 -> 200 after 6.090143s
request 2 -> 200 after 6.089489s
server exit code: 0 at 14:58:09.413
```

```
INFO:     Shutting down
INFO:     "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
INFO 🔄 Graceful shutdown initiated...
INFO ✅ Shutdown complete
INFO:     Finished server process
INFO Received signal 15 — uvicorn will handle graceful shutdown
```

Cả hai request đang chạy đều hoàn thành, request mới bị từ chối, process thoát với exit code 0. Uvicorn chờ request xong rồi mới gọi phần shutdown của `lifespan`, nên vòng lặp chờ trong code không phải in dòng "Waiting for ... in-flight requests". Mỗi request mất khoảng 6 giây vì hàm mock dùng `time.sleep` bên trong endpoint `async`, chặn event loop và làm hai request chạy lần lượt.

### Exercise 5.3: Stateless design

Nếu history nằm trong dict của process, request sau rơi vào instance khác sẽ không thấy history, và restart là mất.

`production/app.py` đưa state ra Redis: `save_session` (dòng 59) ghi bằng `SETEX` với TTL 3600 giây, `load_session` (dòng 68) đọc lại, `append_to_history` (dòng 76) giữ tối đa 20 message. Instance nào cũng đọc được cùng một session.

Một rủi ro trong code mẫu: nếu không kết nối được Redis lúc khởi động, app tự chuyển sang dict trong RAM (dòng 43-44) và chỉ in cảnh báo. Trên production nhiều instance, nên để `/ready` trả 503 thay vì chạy tiếp kiểu stateful.

### Exercise 5.4: Load balancing

```
$ docker compose -p k5-day14-scaling up -d --build --scale agent=3
NAME                       SERVICE   STATUS
k5-day14-scaling-agent-1   agent     Up 20 seconds (healthy)
k5-day14-scaling-agent-2   agent     Up 20 seconds (healthy)
k5-day14-scaling-agent-3   agent     Up 20 seconds (healthy)
k5-day14-scaling-nginx-1   nginx     Up 20 seconds    0.0.0.0:8080->80/tcp
k5-day14-scaling-redis-1   redis     Up 31 seconds (healthy)
```

Gọi 6 lần liên tiếp, header `X-Served-By` xoay vòng đúng thứ tự qua ba địa chỉ:

```
172.21.0.4, 172.21.0.5, 172.21.0.3, 172.21.0.4, 172.21.0.5, 172.21.0.3
```

Nginx lấy cả ba IP của tên `agent` từ DNS của Docker lúc khởi động và chia theo round-robin.

### Exercise 5.5: Test stateless

```
$ python test_stateless.py
Request 1: [instance-5c1d32]
Request 2: [instance-653d2f]
Request 3: [instance-a6cc2a]
Request 4: [instance-5c1d32]
Request 5: [instance-653d2f]
Instances used: {'instance-653d2f', 'instance-5c1d32', 'instance-a6cc2a'}
Total messages: 10
```

Năm request đi qua ba instance mà history vẫn đủ 10 message, vì mọi instance đọc và ghi cùng một session trong Redis.

Script không tắt instance nào, nên tôi thử thêm: tạo session mới, `docker stop k5-day14-scaling-agent-2`, rồi gửi tiếp 6 request.

```
instance-653d2f turn 3 [200 0.123236s]
instance-a6cc2a turn 4 [200 0.151489s]
instance-653d2f turn 5 [200 60.262345s]
instance-a6cc2a turn 6 [200 0.126333s]
instance-653d2f turn 7 [200 0.113117s]
instance-a6cc2a turn 8 [200 0.148637s]
history count 14
```

Cả 6 request trả 200 và history không mất message nào. Một request mất 60 giây: Nginx vẫn gửi tới IP của container đã tắt, chờ hết `proxy_connect_timeout` mặc định 60 giây rồi mới chuyển sang instance khác. Cách khắc phục là đặt `proxy_connect_timeout` ngắn (ví dụ 2 giây) và cho Nginx hỏi lại DNS. Trường `turn` trong response lớn hơn số lượt thật 1 đơn vị (`app.py` dòng 154 cộng thêm 1 sau khi câu hỏi đã nằm trong history).

## Output script chấm Part 6

`python check_production_ready.py` chạy đầy đủ trong `06-lab-complete/` (có Docker), 26/11/2026:

```
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

Kiểm tra thêm trên stack `docker compose` (agent và Redis):

| Trường hợp | Kết quả |
| --- | --- |
| `/health`, `/ready` | 200, 200 |
| `/ask` không có key | 401 |
| `/ask` đúng key | 200 |
| Câu hỏi toàn dấu cách, thiếu `question`, JSON hỏng | 422, nêu rõ lỗi, không lộ stack trace |
| Gọi liên tục | 429 kèm `retry-after: 59` |
| Tắt Redis | `/health` 200, `/ready` 503, `/ask` 503 (mỗi lệnh mất khoảng 8 giây mới báo lỗi) |
| `docker stop` agent | exit code 0, dưới 1 giây |
| Image | 249 MB, chạy bằng `uid=10001(appuser)` |

## AI log

| Ngày | Công cụ | Hỏi gì | Nhận gì | Tôi tự sửa và kiểm tra |
| --- | --- | --- | --- | --- |
| 26/11/2026 | Claude Code | Đọc toàn bộ project, tóm tắt đề, viết tài liệu học | Tóm tắt file, checkpoint, giải thích khái niệm | Mở tài liệu học và làm theo phần chuẩn bị môi trường; hỏi lại khi lệnh `source` báo lỗi do chạy trong PowerShell |
| 26/11/2026 | Claude Code | Sửa lỗi WSL và hướng dẫn setup | Claude sửa `.wslconfig`, cài distro Ubuntu mới; hướng dẫn lệnh cài đặt và cách xử lý lỗi | Tự tạo user Linux, tự cài công cụ và chạy lệnh setup |
| 26/11/2026 | Claude Code | Làm các checkpoint, dừng ở bước làm tay | Claude chạy lệnh Part 1, 2, 4, 5 trên máy tôi, lấy output và soạn câu trả lời cho các phần này; soạn phần so sánh config và pipeline của Part 3 | Tự dừng dịch vụ `PEMHTTPD-x64` để giải phóng cổng 8080, kiểm tra bằng `Get-Service` và `netstat`; mở repo ở cửa sổ ẩn danh để chắc là Public |
| 26/11/2026 | Claude Code | Hoàn thành Part 6 trong `06-lab-complete/` | Claude viết toàn bộ code trong `app/`, `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `railway.toml`, `render.yaml`, rồi chạy script chấm và test thêm | Kiểm tra hành vi của agent trên bản deploy bằng 4 lệnh curl trong terminal Ubuntu: `/health` 200, `/ready` 200, `/ask` không key 401, có key 200 |
| 26/11/2026 | Claude Code | Deploy lên Railway | Claude tạo project, Redis, biến môi trường, deploy bằng CLI và viết `DEPLOYMENT.md` | Tự đăng nhập Railway; mở dashboard xác nhận `agent` và `Redis` đều Online; mở `/health` trên trình duyệt; thấy đường dẫn gốc trả 404 và hỏi lại, được giải thích là app không có route `/`; chụp 3 ảnh |
| 26/11/2026 | Claude Code | Làm Part 7 (CP7, CP8) | Claude thêm metric, sửa `KNOWLEDGE_BASE`, viết workflow CI, sửa `production/Dockerfile`, chạy load test, eval, benchmark, thí nghiệm alert, viết `BENCHMARK_REPORT.md`; cắt và che thanh bookmark trên ảnh chụp | Tự mở Prometheus, Grafana, Jaeger và chụp 4 ảnh: 2 alert cùng firing, dashboard khi có tải, trace chậm, trace lỗi. Ảnh trace lỗi đầu chưa thấy event nên mở chi tiết span và chụp lại có `exception`. Tự sửa họ tên trong báo cáo |
