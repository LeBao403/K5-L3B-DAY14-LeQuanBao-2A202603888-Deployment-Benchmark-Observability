# Benchmark & Observability Report: Day 14

**Họ tên:** Lê Quân Bảo (MSSV: 2A202603888)
**Ngày chạy:** 26/11/2026
**Môi trường:** Intel Core i5-12450H, WSL2 Ubuntu 24.04 (8 CPU, 17,6 GB RAM), Docker 29.9.3, Python 3.12.3. Agent trong stack production bị giới hạn 0,5 CPU và 256 MB mỗi container.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Khi bình thường p95 đo được khoảng 220 ms, nên 500 ms chừa khoảng một lần dự phòng nhưng vẫn bắt được lúc quá tải (1.161,8 ms) |
| Error rate `/ask` | < 2 % | Mock LLM lỗi ngẫu nhiên khoảng 1 %, ngưỡng 2 % không bị vi phạm vì nhiễu thường ngày |
| Accuracy trên golden dataset | ≥ 85 % | v2 ban đầu đạt 91,3 %, ngưỡng này cho phép sai tối đa 3 trong 23 câu và trùng với quality gate trong CI |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

Mỗi lần chạy 300 request vào agent v2.

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.41 | 189.2 | 218.6 | 1693.6 | 1.33% | PASS |
| 10 | 35.85 | 188.5 | 219.9 | 1702.0 | 0.00% | PASS |
| 50 | 108.05 | 194.6 | 272.8 | 1711.4 | 0.67% | PASS |
| 100 | 145.1 | 268.6 | 1161.8 | 1382.9 | 1.00% | FAIL (p95) |

**Nhận xét:** RPS không tăng tuyến tính. Từ 1 lên 10 concurrency, RPS tăng khoảng 8,1 lần; từ 10 lên 50 (gấp 5) chỉ tăng khoảng 3 lần; từ 50 lên 100 (gấp đôi) chỉ tăng 1,34 lần trong khi p95 tăng từ 272,8 ms lên 1.161,8 ms. Ở mức thấp, thời gian chủ yếu là chờ LLM nên thêm request song song gần như được thêm throughput. Ở mức cao, request phải xếp hàng: nhiều khả năng một process uvicorn (một event loop) và máy tạo tải đã tới giới hạn. Tôi chưa đo CPU trong lúc chạy để khẳng định. Mỗi mức chỉ có 300 request (mức 100 chạy khoảng 2 giây) nên p99 còn dao động.

### 2.2 Tail latency

Chạy với concurrency 20.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 189.4 | 217.3 | 223.5 |
| 0.03 (mặc định) | 244.2 | 219.6 | 1690.4 |
| 0.1 | 304.0 | 1677.2 | 1711.1 |

**Nhận xét:** p99 nhạy nhất: chỉ 3 % request chậm đã đẩy p99 từ 223,5 ms lên 1.690,4 ms, trong khi p95 gần như không đổi. Khi tỉ lệ chậm vượt 5 % (0.1), p95 cũng nhảy lên 1.677,2 ms. Average chỉ tăng từ 189,4 lên 304,0 ms nên che mất việc một phần người dùng phải chờ gần 1,7 giây. Vì vậy SLO nên đặt theo p95 hoặc p99.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

Chạy với `MOCK_ERROR_RATE=0` để kết quả không dao động vì lỗi ngẫu nhiên.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100% (23/23) |
| Avg tokens / câu | 57.7 | 109.0 | 113.4 |
| Tổng cost (USD) | 0.000412 | 0.000760 | 0.000789 |
| Cost / câu đúng (USD) | 0.00041235 | 0.00003619 | 0.00003429 |
| Quality gate | FAIL | PASS | PASS |

Lần cuối chạy với `--min-accuracy 1.0 --baseline reports/eval_v2.json`: 2 câu cải thiện, 0 regression.

**Những câu v2 trả lời sai ban đầu và cách sửa:**

| ID | Keyword bị thiếu | Đã sửa gì |
|---|---|---|
| `security-02` | token, hết hạn, chữ ký | Thêm vào `KNOWLEDGE_BASE` tài liệu so sánh API key và JWT, từ khoá kích hoạt `jwt` |
| `scaling-03` | cpu, memory, custom metrics | Thêm tài liệu về Kubernetes HPA, từ khoá kích hoạt `hpa`, `kubernetes` |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:** v2 dùng gần gấp đôi token mỗi câu (109,0 so với 57,7) và tổng cost cao hơn 1,8 lần, nhưng accuracy tăng từ 4,3 % lên 91,3 %. Tính theo mỗi câu trả lời đúng, v2 rẻ hơn v1 khoảng 11 lần. Latency p50 trong eval là 192,6 ms so với 162,8 ms, do thêm bước retrieval và prompt dài hơn. p95 của eval (1.692,1 ms ở v2) chỉ phản ánh vài request chậm trong mẫu 23 câu, không dùng để kết luận về latency.

**Quality gate trong CI:** `.github/workflows/eval.yml` chạy eval trên mỗi pull request với `--min-accuracy 0.85` và baseline `reports/eval_v2_fixed.json`. `run_eval.py` trả exit code 1 khi không đạt, job fail và (khi branch protection yêu cầu job này) PR không merge được. Chạy thử trên máy: eval v1 so với baseline v2 cho exit code 1, báo 20 câu regression. Workflow chưa chạy trên GitHub.

---

## 4. Observability stack (production)

Chạy bằng `docker compose -p k5-day14-observability`. Trước khi chạy được, tôi phải thêm `ENV PYTHONUSERBASE=/home/agent/.local` vào `production/Dockerfile`: user `agent` có home là `/app` nên Python không thấy thư viện ở `/home/agent/.local`, container restart liên tục với `ModuleNotFoundError: No module named 'uvicorn'`. Unit test alert rule (`promtool test rules`) cho `SUCCESS`.

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải: [grafana-dashboard.png](screenshots/grafana-dashboard.png)
- [x] Một trace chậm trong Jaeger: [jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png)
- [x] Một trace lỗi trong Jaeger (có event `exception`): [jaeger-error-trace.png](screenshots/jaeger-error-trace.png)
- [x] Trang Alerts của Prometheus với 2 alert cùng firing: [prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png)

Ảnh Grafana chụp khi đang bật cùng lúc thí nghiệm A và B với 30 user: 15,4 request/s, error rate 20,33 %, p95 1,90 s, 2 instance.

### 4.2 Thí nghiệm "phá hệ thống"

Thời gian tính từ lúc chạy `docker compose up -d` (hoặc `docker pause`) tới lần đầu Prometheus báo `firing`, kiểm tra mỗi 5 giây. A, B, D chạy với 30 user, C và E với 10 user.

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 92 s (pending sau 32 s) | Error rate: 17,8 % lúc firing, p95 không đổi (0,29 s) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 132 s (pending sau 12 s) | Latency: p95 1,92 s, avg 0,66 s |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | 147 s (pending sau 27 s) | Cost burn rate: khoảng 6,0 USD/giờ lúc firing (trung bình 5 phút, còn đang tăng); p95 lên 0,67 s |
| D | `docker pause` 1 instance | `AgentInstanceDown` | 40 s (pending sau 10 s) | Instances up: 2 còn 1. Error rate của agent vẫn 0,4 % dù Locust ghi nhận lỗi 504 |
| E | `AGENT_VERSION=v1` | Không có (theo dõi 180 s, chỉ thấy `AgentInstanceDown` pending lúc container được tạo lại) | Không firing | Retrieval hit ratio mất dữ liệu; tokens/s giảm từ khoảng 700 xuống 360 |
| A+B | Cả hai cùng lúc (để chụp ảnh) | `AgentHighErrorRate`, `AgentHighLatencyP95` | 142 s tới khi cả hai cùng firing | Error rate 20,1 %, p95 1,89 s |

Về alert chi phí: với cấu hình mặc định và 30 user, tốc độ chi đã là khoảng 2,34 USD/giờ, vượt ngưỡng 2 USD/giờ, nên `LLMCostBurnRateHigh` firing ngay cả khi không có sự cố. Vì vậy thí nghiệm C được đo ở 10 user, sau khi alert đã tắt. Ngưỡng này cần đặt theo lưu lượng bình thường của hệ thống.

**Thí nghiệm E không làm alert nào firing. Phát hiện loại sự cố này trong production bằng cách nào?** Metric hạ tầng không thấy câu trả lời đúng hay sai: v1 còn nhanh hơn (p95 0,20 s so với 0,29 s) và rẻ hơn. Cần giám sát chất lượng: chạy eval trên golden dataset trong CI trước khi deploy (ở đây v1 bị chặn vì 20 câu regression), chạy eval định kỳ trên bản đang chạy, chấm mẫu traffic thật (LLM-as-judge hoặc phản hồi người dùng), và đặt alert cho retrieval hit ratio cũng như phiên bản trong `agent_info`.

**Vì sao lỗi 504 không hiện trên dashboard?** Instance bị pause vẫn nhận kết nối nhưng không trả lời, Nginx chờ quá `proxy_read_timeout` rồi trả 504. Request đó chưa được agent xử lý xong nên metric của agent không đếm. Cần thêm số đo ở Nginx hoặc kiểm tra từ bên ngoài.

### 4.3 Debug bằng trace

Trace chậm nhất trong 4 phút được tìm:

- `trace_id`: `0323a2ff06db6eda17a9eecee546d7cc`
- Tổng thời gian: 1737.8 ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1696.2 ms, 97,6 %). `agent.retrieve_context` chỉ 14.5 ms
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T08:39:04.489686+00:00", "level": "INFO", "service": "observable-agent", "instance": "fb941cf32e50", "event": "llm_call", "trace_id": "0323a2ff06db6eda17a9eecee546d7cc", "span_id": "68cd75aa1ab76d13", "request_id": "9ef1a1a233bb", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1695.5}
```

Trace lỗi:

- `trace_id`: `8e2856a77eeb33c81f10b630ec0273c0`, tổng 92.1 ms, HTTP 503
- Span `chat mock-llm-small` (74.8 ms) có `error.type=upstream_unavailable` và event `exception`: `Upstream LLM error: 503 Service Unavailable (mock)`

```json
{"ts": "2026-11-26T08:42:58.604045+00:00", "level": "INFO", "service": "observable-agent", "instance": "1650bab405c2", "event": "llm_error", "trace_id": "8e2856a77eeb33c81f10b630ec0273c0", "span_id": "a87da5573eb38cf7", "request_id": "ff34616ccc44", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

### 4.4 Câu hỏi Exercise 7.1 và 7.4

**7.1, ba loại metric trong `/metrics`:** Counter `http_requests_total{method="POST",route="/ask",status="200"}`; Gauge `agent_in_flight_requests`; Histogram `http_request_duration_seconds_bucket`. Tôi thêm Histogram `agent_question_length_chars` vào `develop/app.py` (câu hỏi 40 ký tự rơi vào bucket `le="50"`).

**7.1, vì sao label `route` dùng `route.path`:** Gọi `/wp-admin`, `/.env`, `/a1b2c3` chỉ tạo một series `route="unmatched",status="404"` với giá trị 3. Nếu dùng URL thật, mỗi URL lạ thành một series mới, bot quét sẽ làm số series tăng không giới hạn và Prometheus hết RAM.

Số đo cho 7.4 lấy bằng PromQL (cửa sổ 2 phút), 30 user, 2 instance: 18,9 request/s, p50 169 ms, p95 291 ms, p99 1.809 ms, avg 225 ms, error rate 0,87 %, retrieval hit ratio 89 %.

1. avg 225 ms, p95 291 ms, nhưng p99 1,8 s. Khoảng cách lớn giữa avg và phần đuôi cho thấy một nhóm nhỏ request (khoảng 3 %) chậm bất thường. p95 của Prometheus được nội suy trong bucket nên cao hơn số Locust đo trực tiếp (khoảng 220 ms).
2. Nginx chia đều: 9,35 và 9,52 request/s cho hai instance.
3. Input 1.385 token/s, output 736 token/s. Prompt gồm system prompt, tài liệu retrieval và câu hỏi nên dài hơn câu trả lời.
4. `curl http://localhost:8080/metrics` trả 404. Nginx chặn đường này vì metric lộ thông tin hệ thống; Prometheus scrape trực tiếp agent trong mạng nội bộ.

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu hàng `/ask` trong `benchmark-results/scale_*_stats.csv`.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 60.14 | 190 | 230 | 1700 | 76 / 7152 (1.06%) |
| 3 | 60.67 | 190 | 220 | 1700 | 84 / 7265 (1.16%) |

Lệnh `docker compose run ... locust` trong đề tự đưa số agent về mặc định (2) vì Locust phụ thuộc vào Nginx và agent. Lần đo đầu của tôi bị như vậy ở cả hai cấu hình nên đã bỏ. Số trên được đo lại với thêm `--no-deps`; Prometheus xác nhận đúng 1 và 3 instance trong suốt lần chạy. Ở 3 instance, request chia khoảng 2.488, 2.421 và 2.447.

**Giải thích kết quả:** Thêm instance gần như không đổi RPS, p95 hay p99. Locust có 100 user, mỗi user nghỉ 0,5 đến 2 giây giữa hai lần gọi, nên tổng tải bị giới hạn ở khoảng 100 / (1,25 + 0,23) ≈ 67 request/s, khớp với RPS tổng đo được (khoảng 66). Một instance đã đủ phục vụ mức này. Latency do LLM quyết định: p95 của LLM call khoảng 198 ms ở cả hai cấu hình, và p99 1.700 ms đến từ các lần LLM chậm. Failures là lỗi 503 do mock LLM, scale không giảm được. Muốn thấy lợi ích của scale thì phải tăng tải tới khi một instance bão hoà.

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. Phải xem percentile: average ổn trong khi p99 chậm gấp nhiều lần.
  2. Số đo chỉ đúng khi điều kiện đo đúng. Lần benchmark đầu chạy sai số instance mà report vẫn trông hợp lý; kiểm tra bằng `up` trong Prometheus mới phát hiện.
  3. Metric hạ tầng không thấy hai loại sự cố: chất lượng câu trả lời giảm và lỗi xảy ra ở tầng load balancer.
- Nếu đưa lên production thật, sẽ thêm: metric 5xx và latency ở Nginx cùng alert tương ứng; kiểm tra synthetic từ bên ngoài; alert cho retrieval hit ratio và điểm eval định kỳ; chi phí theo giờ so với mức nền thay cho ngưỡng cố định; CPU và độ trễ event loop để biết lúc cần scale; Alertmanager để gửi cảnh báo.
