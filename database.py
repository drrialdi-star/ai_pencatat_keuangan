import sqlite3
import pandas as pd
from datetime import datetime
import streamlit as st
from sqlalchemy import text

DEFAULT_DB = "finance.db"

def get_db_type():
    """Menentukan backend penyimpanan: PostgreSQL (jika dikonfigurasi) atau SQLite lokal."""
    try:
        if "connections" in st.secrets and "postgresql" in st.secrets["connections"]:
            return "postgres"
    except Exception:
        pass
    return "sqlite"

def get_sqlite_connection(db_path=DEFAULT_DB):
    """Membuat koneksi SQLite lokal."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path=DEFAULT_DB):
    """Inisialisasi tabel database PostgreSQL Cloud atau SQLite lokal."""
    db_type = get_db_type()
    if db_type == "postgres":
        conn = st.connection("postgresql", type="sql")
        with conn.session as session:
            session.execute(text("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id SERIAL PRIMARY KEY,
                    date VARCHAR(10) NOT NULL,
                    type VARCHAR(10) NOT NULL, -- 'income' atau 'expense'
                    category VARCHAR(50) NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """))
            session.commit()
    else:
        # SQLite
        with get_sqlite_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    type TEXT NOT NULL, -- 'income' atau 'expense'
                    category TEXT NOT NULL,
                    amount REAL NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

def add_transaction(date_str, trans_type, category, amount, description="", db_path=DEFAULT_DB):
    """Menambahkan transaksi baru (mengarahkan otomatis ke Postgres/SQLite)."""
    # Validasi format tanggal
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except (ValueError, TypeError):
        date_str = datetime.now().strftime("%Y-%m-%d")
        
    trans_type = trans_type.lower().strip()
    if trans_type not in ["income", "expense"]:
        trans_type = "expense"
        
    db_type = get_db_type()
    if db_type == "postgres":
        conn = st.connection("postgresql", type="sql")
        with conn.session as session:
            session.execute(
                text("""
                    INSERT INTO transactions (date, type, category, amount, description)
                    VALUES (:date, :type, :category, :amount, :description);
                """),
                {
                    "date": date_str,
                    "type": trans_type,
                    "category": category,
                    "amount": float(amount),
                    "description": description
                }
            )
            session.commit()
            return True
    else:
        # SQLite
        with get_sqlite_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO transactions (date, type, category, amount, description)
                VALUES (?, ?, ?, ?, ?)
            """, (date_str, trans_type, category, amount, description))
            conn.commit()
            return cursor.lastrowid

def get_all_transactions(db_path=DEFAULT_DB):
    """Mengambil riwayat transaksi (mengarahkan otomatis ke Postgres/SQLite)."""
    init_db(db_path)
    db_type = get_db_type()
    
    if db_type == "postgres":
        conn = st.connection("postgresql", type="sql")
        try:
            # Query menggunakan connection bawaan Streamlit (mengembalikan DataFrame)
            # Menggunakan ttl=0 agar data selalu diambil dari DB tanpa cache
            df = conn.query("SELECT * FROM transactions ORDER BY date DESC, id DESC;", ttl=0)
            required_cols = ['id', 'date', 'type', 'category', 'amount', 'description', 'created_at']
            
            # Jika tabel kosong, kembalikan DataFrame kosong terstruktur
            if df.empty:
                return pd.DataFrame(columns=required_cols)
                
            # Pastikan tipe data konsisten
            df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
            df['amount'] = pd.to_numeric(df['amount'], errors='coerce').fillna(0.0)
            return df
        except Exception:
            return pd.DataFrame(columns=['id', 'date', 'type', 'category', 'amount', 'description', 'created_at'])
    else:
        # SQLite
        with get_sqlite_connection(db_path) as conn:
            df = pd.read_sql_query("SELECT * FROM transactions ORDER BY date DESC, id DESC", conn)
        return df

def delete_transaction(transaction_id, db_path=DEFAULT_DB):
    """Menghapus transaksi berdasarkan ID (Postgres/SQLite)."""
    db_type = get_db_type()
    
    if db_type == "postgres":
        conn = st.connection("postgresql", type="sql")
        try:
            with conn.session as session:
                session.execute(
                    text("DELETE FROM transactions WHERE id = :id;"),
                    {"id": int(transaction_id)}
                )
                session.commit()
                return True
        except Exception:
            return False
    else:
        # SQLite
        with get_sqlite_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
            conn.commit()
            return cursor.rowcount > 0

def delete_all_transactions(db_path=DEFAULT_DB):
    """Menghapus seluruh transaksi (Postgres/SQLite)."""
    db_type = get_db_type()
    
    if db_type == "postgres":
        conn = st.connection("postgresql", type="sql")
        try:
            with conn.session as session:
                session.execute(text("DELETE FROM transactions;"))
                session.commit()
                return True
        except Exception:
            return False
    else:
        # SQLite
        with get_sqlite_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM transactions")
            conn.commit()
            return True

def get_financial_summary(db_path=DEFAULT_DB):
    """Mengambil ringkasan keuangan (Pemasukan, Pengeluaran, Saldo)."""
    df = get_all_transactions(db_path)
    if df.empty:
        return {"income": 0.0, "expense": 0.0, "balance": 0.0}
    
    income = df[df["type"] == "income"]["amount"].sum()
    expense = df[df["type"] == "expense"]["amount"].sum()
    balance = income - expense
    
    return {
        "income": float(income),
        "expense": float(expense),
        "balance": float(balance)
    }
