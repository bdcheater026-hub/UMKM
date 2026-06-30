import os
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from supabase import create_client, Client
from dotenv import load_dotenv

from main_jwt import create_access_token, verify_token

load_dotenv()

app = FastAPI(title="Sistem Manajemen UMKM")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

supabase_url: str = os.getenv("SUPABASE_URL")
supabase_key: str = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(supabase_url, supabase_key)

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
UMKM_NAME = os.getenv("UMKM_NAME", "UMKM Sari Nusantara")
DEFAULT_PRODUCTS = [
    {"nama_produk": "Kopi Arabika", "stok": 25, "harga": 18000},
    {"nama_produk": "Keripik Singkong", "stok": 40, "harga": 12000},
    {"nama_produk": "Madu Hutan", "stok": 15, "harga": 35000},
]


class LoginInput(BaseModel):
    username: str
    password: str


class StokInput(BaseModel):
    nama_produk: str
    stok: int
    harga: float


class PesananInput(BaseModel):
    id_barang: int
    jumlah_pesanan: int
    nama_pemesan: str


class StokMasukInput(BaseModel):
    id_barang: int
    jumlah_masuk: int


def normalize_produk(item: dict) -> dict:
    nama = item.get("nama_produk") or item.get("nama_barang") or ""
    stok = item.get("stok")
    if stok is None:
        stok = item.get("jumlah")
    return {
        "id": item.get("id"),
        "nama_produk": nama,
        "nama_barang": nama,
        "stok": stok,
        "jumlah": stok,
        "harga": item.get("harga"),
        "created_at": item.get("created_at"),
        "umkm_username": item.get("umkm_username"),
    }


def normalize_pesanan(item: dict) -> dict:
    raw_nama = item.get("nama_pembeli") or item.get("nama_pemesan") or "Pembeli"
    parts = str(raw_nama).split("|")
    nama_pemesan = parts[0] if parts else raw_nama
    id_barang = None
    jumlah_pesanan = None
    if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
        id_barang = int(parts[1])
        jumlah_pesanan = int(parts[2])
    else:
        id_barang = item.get("id_barang") or item.get("produk_id")
        jumlah_pesanan = item.get("jumlah_pesanan") or item.get("jumlah")

    return {
        "id": item.get("id"),
        "nama_pemesan": nama_pemesan,
        "id_barang": id_barang,
        "jumlah_pesanan": jumlah_pesanan,
        "status": item.get("status") or "Diproses",
        "total_harga": item.get("total_harga"),
        "created_at": item.get("created_at"),
    }


def seed_default_products():
    try:
        existing = supabase.table("produk").select("id").limit(1).execute()
        if not existing.data:
            payload = [
                {
                    "nama_produk": product["nama_produk"],
                    "stok": product["stok"],
                    "harga": product["harga"],
                }
                for product in DEFAULT_PRODUCTS
            ]
            supabase.table("produk").insert(payload).execute()
    except Exception:
        pass


seed_default_products()


# --- AUTH ---
@app.post("/login", tags=["Autentikasi"])
def login(data: LoginInput):
    if data.username != ADMIN_USERNAME or data.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Email atau password salah")
    token = create_access_token({"username": data.username, "role": "admin"})
    return {"message": "Login berhasil", "token": token}


@app.get("/umkm", tags=["Umkm"])
def profil_umkm():
    return {"nama_umkm": UMKM_NAME, "default_produk": DEFAULT_PRODUCTS}


# --- STOK UTAMA ---
@app.get("/stok", tags=["Stok"])
def lihat_stok(user: dict = Depends(verify_token)):
    response = supabase.table("produk").select("*").order("id").execute()
    return {"data": [normalize_produk(item) for item in response.data]}


@app.post("/stok", tags=["Stok"])
def tambah_stok(stok: StokInput, user: dict = Depends(verify_token)):
    payload = {
        "nama_produk": stok.nama_produk,
        "stok": stok.stok,
        "harga": stok.harga,
    }
    response = supabase.table("produk").insert([payload]).execute()
    return {"data": [normalize_produk(item) for item in response.data]}


@app.put("/stok/{id_barang}", tags=["Stok"])
def update_stok(id_barang: int, stok: StokInput, user: dict = Depends(verify_token)):
    payload = {
        "nama_produk": stok.nama_produk,
        "stok": stok.stok,
        "harga": stok.harga,
    }
    response = supabase.table("produk").update(payload).eq("id", id_barang).execute()
    return {"data": [normalize_produk(item) for item in response.data]}


@app.delete("/stok/{id_barang}", tags=["Stok"])
def hapus_stok(id_barang: int, user: dict = Depends(verify_token)):
    supabase.table("produk").delete().eq("id", id_barang).execute()
    return {"message": "Dihapus"}


# --- STOK MASUK ---
@app.post("/stok-masuk", tags=["Stok Masuk"])
def tambah_stok_masuk(data: StokMasukInput, user: dict = Depends(verify_token)):
    barang = supabase.table("produk").select("*").eq("id", data.id_barang).execute()
    if not barang.data:
        raise HTTPException(status_code=404, detail="Produk tidak ditemukan")

    stok_baru = int(barang.data[0].get("stok", 0)) + data.jumlah_masuk
    supabase.table("produk").update({"stok": stok_baru}).eq("id", data.id_barang).execute()
    return {"message": "Stok berhasil ditambahkan"}


@app.get("/stok-masuk", tags=["Stok Masuk"])
def lihat_stok_masuk(user: dict = Depends(verify_token)):
    response = supabase.table("produk").select("*").order("id", desc=True).limit(10).execute()
    return {"data": [normalize_produk(item) for item in response.data]}


# --- PESANAN ---
@app.get("/pesanan", tags=["Pesanan"])
def lihat_pesanan(user: dict = Depends(verify_token)):
    response = supabase.table("pesanan").select("*").order("id", desc=True).execute()
    return {"data": [normalize_pesanan(item) for item in response.data]}


@app.post("/pesanan", tags=["Pesanan"])
def buat_pesanan(pesanan: PesananInput, user: dict = Depends(verify_token)):
    cek_stok = supabase.table("produk").select("stok", "harga").eq("id", pesanan.id_barang).execute()
    if not cek_stok.data or int(cek_stok.data[0].get("stok", 0)) < pesanan.jumlah_pesanan:
        raise HTTPException(status_code=400, detail="Stok saat ini tidak mencukupi untuk dipesan")

    harga_produk = float(cek_stok.data[0].get("harga", 0) or 0)
    payload = {
        "nama_pembeli": f"{pesanan.nama_pemesan}|{pesanan.id_barang}|{pesanan.jumlah_pesanan}",
        "total_harga": harga_produk * pesanan.jumlah_pesanan,
        "status": "Diproses",
    }
    response = supabase.table("pesanan").insert([payload]).execute()
    created = response.data[0] if response.data else {}
    return {"data": [normalize_pesanan(created)]}


@app.put("/pesanan/{id_pesanan}/selesai", tags=["Pesanan"])
def selesai_pesanan(id_pesanan: int, user: dict = Depends(verify_token)):
    pesanan = supabase.table("pesanan").select("*").eq("id", id_pesanan).execute()
    if not pesanan.data:
        raise HTTPException(status_code=404, detail="Pesanan tidak ditemukan")

    data_pes = normalize_pesanan(pesanan.data[0])
    if data_pes.get("status") == "Selesai":
        raise HTTPException(status_code=400, detail="Pesanan sudah selesai")

    id_barang = data_pes.get("id_barang")
    qty = data_pes.get("jumlah_pesanan") or 1

    cek_stok = supabase.table("produk").select("stok").eq("id", id_barang).execute()
    if not cek_stok.data or int(cek_stok.data[0].get("stok", 0)) < qty:
        raise HTTPException(status_code=400, detail="Gagal diselesaikan: Stok barang habis/kurang")

    sisa_stok = int(cek_stok.data[0].get("stok", 0)) - qty
    supabase.table("produk").update({"stok": sisa_stok}).eq("id", id_barang).execute()

    response = supabase.table("pesanan").update({"status": "Selesai"}).eq("id", id_pesanan).execute()
    return {"data": [normalize_pesanan(item) for item in response.data]}


@app.delete("/pesanan/{id_pesanan}", tags=["Pesanan"])
def hapus_pesanan(id_pesanan: int, user: dict = Depends(verify_token)):
    supabase.table("pesanan").delete().eq("id", id_pesanan).execute()
    return {"message": "Pesanan Dibatalkan"}