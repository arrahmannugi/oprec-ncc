# Sistem Manajemen Inventori

REST API sederhana menggunakan Python FastAPI untuk manajemen inventori dan fondasi deployment ke VPS.

## Fitur

- Endpoint `GET /health`
- Mengembalikan status `ok`
- Mengembalikan timestamp UTC saat request diterima
- CRUD inventori sederhana dengan validasi SKU, stok, lokasi, dan minimum stock
- Endpoint untuk daftar item, item detail, item low-stock, tambah, ubah, dan hapus item
- Data tersimpan di PostgreSQL saat dijalankan lewat Docker Compose
- Siap dijalankan dengan Docker dan Docker Compose

## Struktur Proyek

- `app/main.py` - Aplikasi FastAPI dan endpoint health plus CRUD inventori berbasis PostgreSQL
- `requirements.txt` - Daftar dependency Python
- `Dockerfile` - Konfigurasi build image container
- `docker-compose.yml` - Konfigurasi orkestrasi service
- `.dockerignore` - Filter file agar build context lebih ringan

## Menjalankan Aplikasi Secara Lokal

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Setelah itu akses:

- `http://localhost:8000/health`
- `http://localhost:8000/docs`

Contoh endpoint inventori:

- `GET http://localhost:8000/items`
- `POST http://localhost:8000/items`
- `GET http://localhost:8000/items/1`
- `PUT http://localhost:8000/items/1`
- `PATCH http://localhost:8000/items/1`
- `DELETE http://localhost:8000/items/1`
- `GET http://localhost:8000/items/low-stock`

Contoh request JSON untuk `POST /items`:

```json
{
	"sku": "SKU-001",
	"name": "Keyboard Mechanical",
	"quantity": 25,
	"location": "warehouse-1",
	"minimum_stock": 10
}
```

Contoh response sukses `POST /items`:

```json
{
	"id": 1,
	"sku": "SKU-001",
	"name": "Keyboard Mechanical",
	"quantity": 25,
	"location": "warehouse-1",
	"minimum_stock": 10,
	"created_at": "2026-04-15T12:00:00+00:00",
	"updated_at": "2026-04-15T12:00:00+00:00"
}
```

Contoh response `GET /health`:

```json
{
	"status": "ok",
	"timestamp": "2026-04-15T12:00:00+00:00"
}
```

## Menjalankan dengan Docker

Build image:

```bash
docker build -t inventory-api:latest .
```

Jalankan container:

```bash
docker run -d --name inventory-api -p 8000:8000 inventory-api:latest
```

Catatan: jika menjalankan tanpa Docker Compose, set variabel `DATABASE_URL` ke PostgreSQL yang tersedia. Jika tidak, aplikasi akan memakai SQLite lokal sebagai fallback.

## Menjalankan dengan Docker Compose

```bash
docker compose up -d --build
```

Stop service:

```bash
docker compose down
```

Compose akan menjalankan dua service: aplikasi FastAPI dan PostgreSQL. Aplikasi menunggu database siap terlebih dahulu lewat healthcheck.

## Penjelasan Dockerfile Baris per Baris

### Stage Builder

- `FROM python:3.12-slim AS builder` - Memakai image Python slim agar ukuran dasar lebih kecil dan stage ini diberi nama `builder`.
- `ENV PYTHONDONTWRITEBYTECODE=1` - Mencegah Python membuat file `.pyc`.
- `ENV PYTHONUNBUFFERED=1` - Membuat log Python keluar langsung tanpa buffering.
- `ENV PIP_NO_CACHE_DIR=1` - Menghindari cache pip agar image lebih kecil.
- `ENV PIP_DISABLE_PIP_VERSION_CHECK=1` - Mengurangi noise dan sedikit mempercepat proses install.
- `WORKDIR /build` - Menentukan direktori kerja saat proses build.
- `COPY requirements.txt .` - Menyalin file dependency ke container build.
- `RUN python -m venv /opt/venv` - Membuat virtual environment untuk dependency aplikasi.
- `&& . /opt/venv/bin/activate` - Mengaktifkan virtual environment sebelum install paket.
- `&& pip install --upgrade pip` - Memastikan pip terbaru dipakai.
- `&& pip install --no-cache-dir -r requirements.txt` - Menginstal dependency aplikasi tanpa menyimpan cache.

### Stage Runtime

- `FROM python:3.12-slim AS runtime` - Memulai stage akhir yang lebih bersih untuk produksi.
- `ENV PYTHONDONTWRITEBYTECODE=1` - Tetap mencegah file bytecode di runtime.
- `ENV PYTHONUNBUFFERED=1` - Tetap menjaga log tampil real time.
- `ENV PATH="/opt/venv/bin:$PATH"` - Menambahkan binary dari virtual environment ke PATH.
- `ENV APP_MODULE="app.main:app"` - Menyimpan referensi module FastAPI yang akan dijalankan.
- `ENV APP_HOST="0.0.0.0"` - Mengikat service ke semua interface jaringan container.
- `ENV APP_PORT=8000` - Menentukan port default aplikasi.
- `ENV DATABASE_URL="sqlite:///./inventory.db"` - Menyediakan fallback database lokal saat container dijalankan tanpa Compose.
- `WORKDIR /app` - Menentukan direktori kerja aplikasi di runtime.
- `COPY --from=builder /opt/venv /opt/venv` - Memindahkan virtual environment dari stage builder ke runtime.
- `COPY app ./app` - Menyalin source code aplikasi ke image akhir.
- `EXPOSE 8000` - Mendokumentasikan bahwa container menggunakan port 8000.
- `HEALTHCHECK ...` - Mengecek endpoint `/health` secara berkala untuk mendeteksi container yang tidak sehat.
- `CMD ["sh", "-c", "uvicorn ${APP_MODULE} --host ${APP_HOST} --port ${APP_PORT}"]` - Menjalankan Uvicorn dengan parameter dari environment variable.

## Penjelasan Docker Compose Baris per Baris

- `services:` - Awal definisi service yang akan dijalankan.
- `inventory-api:` - Nama service untuk aplikasi inventori.
- `build:` - Instruksi bahwa image dibangun dari source lokal.
- `context: .` - Build context diambil dari folder proyek saat ini.
- `dockerfile: Dockerfile` - Menentukan file Dockerfile yang dipakai.
- `container_name: inventory-api` - Memberi nama tetap pada container agar mudah dikenali.
- `restart: unless-stopped` - Container akan otomatis restart kecuali dihentikan manual.
- `ports:` - Bagian pemetaan port host dan container.
- `- "8000:8000"` - Port 8000 di VPS diteruskan ke port 8000 di container.
- `environment:` - Variabel environment yang digunakan saat container berjalan.
- `APP_MODULE: app.main:app` - Menentukan module FastAPI yang dieksekusi.
- `APP_HOST: 0.0.0.0` - Membuat aplikasi bisa diakses dari luar container.
- `APP_PORT: 8000` - Menetapkan port layanan di dalam container.
- `DATABASE_URL: postgresql+psycopg://inventory:inventory@db:5432/inventorydb` - Connection string untuk PostgreSQL service `db`.
- `depends_on:` - Memastikan aplikasi hanya start setelah database sehat.
- `db:` - Service PostgreSQL untuk penyimpanan data inventori.
- `image: postgres:16-alpine` - Memakai image PostgreSQL yang ringan.
- `POSTGRES_DB: inventorydb` - Nama database yang dibuat otomatis saat container pertama kali start.
- `POSTGRES_USER: inventory` - Username database.
- `POSTGRES_PASSWORD: inventory` - Password database.
- `volumes:` - Menyimpan data PostgreSQL agar tidak hilang saat container direstart.
- `healthcheck:` - Mengecek kesiapan PostgreSQL sebelum aplikasi mengaksesnya.

## Catatan Deployment VPS

- Untuk deployment VPS, kamu bisa memakai Azure Student Pack dan membuat Linux Virtual Machine di Azure.
- Pastikan port `8000` dibuka di Network Security Group Azure jika langsung mengakses aplikasi tanpa reverse proxy.
- Jika memakai reverse proxy seperti Nginx, buka port `80` dan `443`, lalu arahkan ke `127.0.0.1:8000`.
- Untuk production, gunakan user non-root, update dependency secara berkala, dan aktifkan backup database.
- Data inventori sekarang tersimpan di PostgreSQL saat dijalankan dengan Docker Compose.

## Nginx + HTTPS (Azure VM)

Konfigurasi ini menambahkan reverse proxy Nginx dengan TLS Let's Encrypt agar akses aplikasi lewat `https://domain-kamu`.

File tambahan:

- `docker-compose.nginx.yml` - Overlay Compose untuk Nginx dan Certbot.
- `nginx/conf.d/inventory.conf` - Konfigurasi reverse proxy dan TLS.

Sebelum mulai:

1. Arahkan DNS `A record` domain ke Public IP Azure VM.
2. Buka port `80` dan `443` di Network Security Group Azure.
3. Edit `nginx/conf.d/inventory.conf`, ganti `your-domain.example.com` dengan domain asli kamu.

Jalankan service aplikasi + database:

```bash
docker compose up -d --build inventory-api db
```

Generate sertifikat Let's Encrypt (pertama kali):

```bash
docker compose -f docker-compose.yml -f docker-compose.nginx.yml run --rm certbot \
	certonly --webroot -w /var/www/certbot \
	-d your-domain.example.com \
	--email kamu@email.com --agree-tos --no-eff-email
```

Jalankan Nginx setelah sertifikat berhasil dibuat:

```bash
docker compose -f docker-compose.yml -f docker-compose.nginx.yml up -d nginx
```

Deploy full stack HTTPS:

```bash
docker compose -f docker-compose.yml -f docker-compose.nginx.yml up -d --build
```

Uji endpoint:

- `https://your-domain.example.com/health`
- `https://your-domain.example.com/docs`

Renew sertifikat (jalankan periodik, misalnya via cron):

```bash
docker compose -f docker-compose.yml -f docker-compose.nginx.yml run --rm certbot \
	renew --webroot -w /var/www/certbot
docker compose -f docker-compose.yml -f docker-compose.nginx.yml exec nginx nginx -s reload
```

Contoh cron renewal otomatis harian jam 03:00:

```bash
0 3 * * * cd /path/ke/proyek && docker compose -f docker-compose.yml -f docker-compose.nginx.yml run --rm certbot renew --webroot -w /var/www/certbot && docker compose -f docker-compose.yml -f docker-compose.nginx.yml exec nginx nginx -s reload
```

## Panduan Singkat Azure Student Pack

1. Masuk ke Azure Portal dengan akun mahasiswa yang terdaftar di Student Pack.
2. Buat resource group baru untuk proyek ini.
3. Buat Linux Virtual Machine, rekomendasi Ubuntu 22.04 LTS.
4. Saat konfigurasi jaringan, pastikan port `22` untuk SSH dibuka.
5. Jika ingin akses langsung ke API, buka juga port `8000` atau gunakan Nginx di port `80` dan `443`.
6. Login ke VM via SSH.
7. Install Docker dan Docker Compose.
8. Upload atau clone source code proyek ini ke VM.
9. Jalankan `docker compose up -d --build`.
10. Uji endpoint `http://IP-VM:8000/health`.

## Perintah Instalasi Docker di Ubuntu Azure VM

```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo \
	"deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
	$(. /etc/os-release && echo \"$VERSION_CODENAME\") stable" | \
	sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Setelah logout dan login lagi, jalankan:

```bash
docker --version
docker compose version
```
