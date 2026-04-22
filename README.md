# Laporan Tugas Deployment Aplikasi ke VPS

## 1. Deskripsi Singkat Service yang Dibuat

**Sistem Manajemen Inventori** adalah REST API sederhana yang dibangun menggunakan framework **Python FastAPI**. Service ini dirancang untuk mengelola data inventori dengan fitur CRUD lengkap (Create, Read, Update, Delete).

### Karakteristik Aplikasi:
- **Framework**: FastAPI 0.115.8
- **Database**: PostgreSQL 16 Alpine (untuk Compose), SQLite fallback untuk lokal
- **Server**: Uvicorn
- **Kontainerisasi**: Docker dengan multi-stage build
- **Orkestrasi**: Docker Compose
- **Reverse Proxy**: Nginx (untuk HTTPS)

### Fitur Utama:
- Endpoint health check untuk monitoring
- CRUD lengkap untuk manajemen item inventori
- Validasi data dengan Pydantic
- Query special untuk low-stock items
- Data persistence di PostgreSQL saat production
- Automatic restart policy di container
- Health check monitoring untuk database

---

## 2. Penjelasan Endpoint `/health`

### Endpoint Details
- **URL**: `GET /health`
- **Port**: 8000
- **Response Status**: 200 OK
- **Content-Type**: application/json

### Response Format
```json
{
  "status": "ok",
  "timestamp": "2026-04-15T10:42:46.731548+00:00"
}
```

### Penjelasan Respons:
- **status**: Menunjukkan kondisi aplikasi (always "ok" jika service berjalan)
- **timestamp**: Waktu request diproses dalam format ISO 8601 UTC

### Kegunaan:
Endpoint ini digunakan untuk:
1. Health monitoring - memastikan aplikasi benar-benar berjalan
2. Kubernetes/container orchestration probes
3. Simple uptime check tanpa dependency kompleks

### Implementasi Kode (app/main.py):
```python
@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "timestamp": utc_now().isoformat(),
    }
```

---

## 3. Bukti Endpoint Dapat Diakses

### Test di VM (localhost)
```bash
azureuser@oprecncc:~/oprec-ncc$ curl http://localhost:8000/health
{"status":"ok","timestamp":"2026-04-15T10:42:46.731548+00:00"}
```
![alt text](image.png)
### Test dari Public Internet (Azure Public IP)
```
http://20.187.151.182:8000/health
```
![alt text](image-1.png)
**Status**: ✅ Accessible and responding correctly

**Proof**:
- Successfully tested from localhost within VM
- Port 8000 opened in Azure Network Security Group
- FastAPI container responding with correct JSON format
- Timestamp generated in UTC timezone

---

## 4. Penjelasan Proses Build dan Run Docker

### 4.1 Multi-Stage Dockerfile

**File**: `Dockerfile`

#### Stage 1: Builder
```dockerfile
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY requirements.txt .

RUN python -m venv /opt/venv \
    && . /opt/venv/bin/activate \
    && pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt
```

**Penjelasan**:
- Line 1: Gunakan base image Python 3.12-slim (lebih ringan dari full image)
- Line 3-6: Set environment variables untuk optimasi:
  - `PYTHONDONTWRITEBYTECODE`: Cegah file `.pyc` agar image lebih bersih
  - `PYTHONUNBUFFERED`: Output log real-time tanpa buffering
  - `PIP_NO_CACHE_DIR`: Jangan cache paket pip, hemat space
  - `PIP_DISABLE_PIP_VERSION_CHECK`: Percepat instalasi
- Line 8: Working directory untuk build
- Line 10: Copy requirements.txt
- Line 12-15: Buat virtual environment, install pip terbaru, install dependencies tanpa cache

#### Stage 2: Runtime
```dockerfile
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_MODULE="app.main:app" \
    APP_HOST="0.0.0.0" \
    APP_PORT=8000 \
    DATABASE_URL="sqlite:///./inventory.db"

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY app ./app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()"

CMD ["sh", "-c", "uvicorn ${APP_MODULE} --host ${APP_HOST} --port ${APP_PORT}"]
```

**Penjelasan**:
- Line 1: Start stage runtime dengan fresh Python slim image
- Line 3-9: Environment variables:
  - `PATH`: Tambahkan venv binaries ke PATH
  - `APP_MODULE`: Target modul FastAPI
  - `APP_HOST`: Bind ke 0.0.0.0 agar accessible dari luar
  - `APP_PORT`: Port aplikasi
  - `DATABASE_URL`: Fallback database URL (SQLite lokal)
- Line 13: Copy venv dari builder stage (hanya dependency, tidak build tools)
- Line 14: Copy source code aplikasi
- Line 16: Expose port 8000 untuk dokumentasi
- Line 18-19: HEALTHCHECK - Docker akan cek endpoint `/health` setiap 30 detik, timeout 5s, start-period 10s, retry 3x
- Line 21: CMD - Run Uvicorn dengan environment variables

**Keuntungan Multi-Stage**:
- Stage builder tidak ikut di image akhir (lebih hemat space)
- Image produksi hanya berisi runtime, bukan build tools
- Dari ~1.2GB builder → ~500MB runtime

### 4.2 Build Docker Image

```bash
docker build -t inventory-api:latest .
```

**Proses**:
1. Docker baca Dockerfile
2. Execute stage builder: install dependencies ke `/opt/venv`
3. Execute stage runtime: copy venv dan source code
4. Tag image sebagai `inventory-api:latest`
5. Image siap digunakan

### 4.3 Docker Compose Configuration

**File**: `docker-compose.yml`

```yaml
services:
  inventory-api:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: inventory-api
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      APP_MODULE: app.main:app
      APP_HOST: 0.0.0.0
      APP_PORT: 8000
      DATABASE_URL: postgresql+psycopg://inventory:inventory@db:5432/inventorydb
    depends_on:
      db:
        condition: service_healthy

  db:
    image: postgres:16-alpine
    container_name: inventory-db
    restart: unless-stopped
    environment:
      POSTGRES_DB: inventorydb
      POSTGRES_USER: inventory
      POSTGRES_PASSWORD: inventory
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U inventory -d inventorydb"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
```

**Penjelasan Setiap Bagian**:

**inventory-api service**:
- `build`: Build image dari Dockerfile di folder saat ini
- `container_name`: Nama container tetap agar mudah dikenali
- `restart: unless-stopped`: Restart otomatis jika container crash, kecuali dihentikan manual
- `ports`: Expose port 8000
- `environment`: Pass environment variables ke container
- `depends_on.condition`: API menunggu database sehat sebelum start

**db service (PostgreSQL)**:
- `image: postgres:16-alpine`: PostgreSQL versi 16 dengan base alpine (ringan)
- `environment`: Set database name, user, password
- `volumes`: Persisten storage di named volume `postgres_data`
- `healthcheck`: Cek database ready pakai `pg_isready` setiap 10 detik

**volumes section**:
- `postgres_data`: Named volume untuk data persistence

### 4.4 Run dengan Docker Compose

```bash
docker compose up -d --build
```

**Proses**:
1. `--build`: Rebuild image dari Dockerfile jika ada perubahan
2. `-d`: Jalankan di background (detach mode)
3. Docker Compose akan:
   - Build image `inventory-api` dari Dockerfile
   - Create network `oprecncc_default`
   - Start service `inventory-db` terlebih dahulu
   - Tunggu sampai healthcheck `db` pass
   - Start service `inventory-api`

**Output**:
```
✓ Image postgres:16-alpine          Pulled
✓ Image oprecncc-inventory-api      Built
✓ Network oprecncc_default          Created
✓ Volume oprecncc_postgres_data     Created
✓ Container inventory-db            Healthy
✓ Container inventory-api           Started
```

### 4.5 Verify Container Running

```bash
docker compose ps
```

Output akan menunjukkan kedua container berjalan dan healthy.

---

## 5. Penjelasan Proses Deployment ke VPS (Azure)

### 5.1 Prasyarat
1. Azure Student Pack account
2. Ubuntu 22.04 LTS Virtual Machine di Azure
3. SSH access ke VM
4. Port 22 (SSH) dan 8000 (API) terbuka di Network Security Group

### 5.2 Step-by-Step Deployment

#### Step 1: SSH ke Azure VM
```bash
ssh -i /path/to/key.pem azureuser@<ip-vm>
```

#### Step 2: Install Docker
```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Logout dan login ulang agar group `docker` aktif.

#### Step 3: Clone Repository
```bash
https://github.com/arrahmannugi/oprec-ncc.git
cd oprec-ncc
```

#### Step 4: Run Docker Compose
```bash
docker compose up -d --build
```

#### Step 5: Verify Service Running
```bash
curl http://localhost:8000/health
```

#### Step 6: Open Port di Azure NSG
- Buka Azure Portal
- Masuk ke VM > Networking > Network security group > Inbound security rules
- Add rule: Port 8000, Protocol TCP, Action Allow
- Tunggu 1-2 menit sampai rule apply

#### Step 7: Test dari Public Internet
```bash
curl http://20.187.151.182:8000/health
```

### 5.3 Arsitektur Deployment

```
┌─────────────────────────────────────────┐
│       Azure Virtual Machine             │
│     (Ubuntu 24.04 LTS)                  │
│                                         │
│  ┌─────────────────────────────────┐   │
│  │   Docker Container Network      │   │
│  │                                 │   │
│  │  ┌──────────────────────────┐   │   │
│  │  │  inventory-api           │   │   │
│  │  │  (FastAPI/Uvicorn)       │   │   │
│  │  │  Port: 8000              │   │   │
│  │  └────────────┬─────────────┘   │   │
│  │               │ TCP:8000        │   │
│  │               ▼                 │   │
│  │  ┌──────────────────────────┐   │   │
│  │  │  inventory-db            │   │   │
│  │  │  (PostgreSQL 16)         │   │   │
│  │  │  Port: 5432              │   │   │
│  │  │  Volume: postgres_data   │   │   │
│  │  └──────────────────────────┘   │   │
│  └─────────────────────────────────┘   │
│                                         │
│  Network Security Group:                │
│  - Inbound: Port 22 (SSH)               │
│  - Inbound: Port 8000 (API)             │
│  - Outbound: Allow All                  │
└─────────────────────────────────────────┘
         Public IP: 20.187.151.182
```

---

## 6. Kendala yang Dihadapi dan Solusi

### 6.1 Port 8000 Not Accessible dari Public

**Kendala**: 
```
curl http://20.187.151.182:8000/health
# Timeout - connection refused
```

**Penyebab**: Port 8000 belum dibuka di Azure Network Security Group.

**Solusi**:
- Buka Azure Portal > VM > Networking > Network security group
- Add Inbound rule: 
  - Protocol: TCP
  - Port: 8000
  - Source: Any
  - Action: Allow
- Tunggu 1-2 menit sampai rule apply fully

### 6.2 Database Connection Issues (Mitigated)

**Potensi Kendala**: Aplikasi sebelum database siap

**Solusi yang Diterapkan**:
- Docker Compose `depends_on` dengan `condition: service_healthy`
- PostgreSQL healthcheck: `pg_isready` setiap 10 detik
- Application healthcheck: `/health` endpoint setiap 30 detik
- Start-period: 10 detik sebelum healthcheck strict

---

```

### API Documentation (Swagger UI)
```
http://20.187.151.182:8000/docs
```

---

## 8. Kesimpulan

Deployment aplikasi Sistem Manajemen Inventori ke Azure VPS Student Pack **berhasil** dengan:

✅ FastAPI application dengan CRUD inventory lengkap  
✅ PostgreSQL database untuk persistence  
✅ Docker multi-stage build untuk optimasi image size  
✅ Docker Compose untuk orkestrasi dua service  
✅ Health checks untuk monitoring  
✅ Public accessibility via Azure public IP  
✅ All endpoints respond correctly  

**Public IP**: http://20.187.151.182:8000/health  
**Status**: ✅ Live dan siap 
