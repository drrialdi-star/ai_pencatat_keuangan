import os
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json

from database import (
    init_db, add_transaction, get_all_transactions,
    delete_transaction, delete_all_transactions, get_financial_summary,
    get_db_type
)

# Load environment variables dari file .env
load_dotenv()

# Inisialisasi database SQLite
init_db()

# Page Configuration
st.set_page_config(
    page_title="AI Dompetku - Asisten Finansial Pintar",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Premium Styling
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }
    
    .gradient-text {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(135deg, #6366f1 0%, #a855f7 50%, #ec4899 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 25px;
        text-align: left;
    }
    
    /* Card design */
    .metric-card {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(128, 128, 128, 0.15);
        border-radius: 16px;
        padding: 22px;
        box-shadow: 0 8px 32px 0 rgba(31, 38, 135, 0.05);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        margin-bottom: 15px;
        transition: transform 0.3s ease, box-shadow 0.3s ease;
    }
    .metric-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 12px 40px 0 rgba(31, 38, 135, 0.08);
        border-color: rgba(128, 128, 128, 0.25);
    }
    
    .metric-title {
        font-size: 0.85rem;
        font-weight: 600;
        color: #888896;
        text-transform: uppercase;
        letter-spacing: 0.8px;
    }
    
    .metric-value {
        font-size: 1.85rem;
        font-weight: 700;
        margin-top: 8px;
    }
    
    /* Transaction list scroll */
    .transaction-scroll {
        max-height: 400px;
        overflow-y: auto;
        padding-right: 5px;
    }
</style>
""", unsafe_allow_html=True)

# Helper: Format Rupiah
def format_rupiah(value):
    return f"Rp {value:,.0f}".replace(",", ".")

# Gemini API Client Setup
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    # Coba baca dari Streamlit Secrets
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except KeyError:
        pass

# Sidebar Configuration
with st.sidebar:
    st.markdown("<div style='text-align: center; margin-bottom: 10px;'><span style='font-size: 4rem;'>🪙</span></div>", unsafe_allow_html=True)
    st.markdown("<h2 style='text-align: center; margin-top: 0;'>AI Dompetku</h2>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: #888; font-size: 0.9rem;'>Asisten Keuangan Pribadi AI Pintar</p>", unsafe_allow_html=True)
    
    # Indikator Tipe Database
    db_type = get_db_type()
    if db_type == "postgres":
        st.info("☁️ Penyimpanan: Postgres Cloud")
    else:
        st.info("📁 Penyimpanan: SQLite Lokal")
        
    st.markdown("---")
    
    # Deteksi status API key
    if api_key:
        st.success("🔑 API Key terdeteksi secara otomatis (.env / Secrets)")
        use_custom_key = st.checkbox("Gunakan API Key Kustom")
    else:
        st.warning("⚠️ API Key tidak terdeteksi")
        use_custom_key = True
        
    custom_api_key = None
    if use_custom_key:
        custom_api_key = st.text_input(
            "Masukkan Gemini API Key:", 
            type="password", 
            help="Dapatkan API Key gratis di Google AI Studio (https://aistudio.google.com/)"
        )
        if custom_api_key:
            api_key = custom_api_key
            st.success("Menggunakan API Key Kustom.")

    st.markdown("---")
    st.markdown("### ⚙️ Manajemen Data")
    
    # Fitur Export CSV
    df_all = get_all_transactions()
    if not df_all.empty:
        csv_data = df_all.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Unduh Data (CSV)",
            data=csv_data,
            file_name=f"transaksi_dompetku_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            use_container_width=True
        )
    
    # Fitur Hapus Semua Transaksi dengan konfirmasi
    if st.button("🚨 Reset Semua Data", use_container_width=True):
        st.session_state.confirm_reset = True
        
    if st.session_state.get("confirm_reset", False):
        st.warning("Apakah Anda yakin ingin menghapus seluruh data transaksi? Tindakan ini tidak dapat dibatalkan.")
        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("Ya, Hapus", key="confirm_yes", use_container_width=True):
                delete_all_transactions()
                st.success("Seluruh data transaksi berhasil dihapus!")
                st.session_state.confirm_reset = False
                st.session_state.messages = [
                    {"role": "assistant", "content": "Database telah direset. Ada yang bisa saya bantu catat lagi?"}
                ]
                st.rerun()
        with col_no:
            if st.button("Batal", key="confirm_no", use_container_width=True):
                st.session_state.confirm_reset = False
                st.rerun()
                
    st.markdown("---")
    st.markdown(
        "<div style='font-size: 0.8rem; color: #888; text-align: center;'>"
        "Dibuat dengan ❤️ menggunakan Streamlit & Gemini API"
        "</div>", 
        unsafe_allow_html=True
    )

# Pydantic Schema untuk Parsing Transaksi Finansial
class TransactionParse(BaseModel):
    action: str = Field(description="Action to take. Must be one of: 'add' (to record transaction), 'query' (to ask/inquire about transactions), 'reset' (to delete all transactions), or 'chat' (for general chat/greetings/help).")
    type: str = Field(description="Type of transaction. Must be 'income' (for earnings/transfer in) or 'expense' (for buying/paying) or 'none' if not adding a transaction.")
    category: str = Field(description="Transaction category in Indonesian (e.g. Makanan & Minuman, Transportasi, Belanja, Gaji, Hiburan, Tagihan, Investasi, Lain-lain). Return 'none' if not adding.")
    amount: float = Field(description="Numeric value of transaction amount. Default to 0 if not adding.")
    description: str = Field(description="Short description of the transaction in Indonesian. Default to 'none' if not adding.")
    date: str = Field(description="Date of transaction in YYYY-MM-DD format. Default to today if not specified. Return 'none' if not adding.")
    reply: str = Field(description="A brief friendly response in Indonesian confirming the action, explaining what was saved, or answering the user.")

# Header Aplikasi
st.markdown("<div class='gradient-text'>💰 AI Dompetku: Pencatatan Keuangan Cerdas</div>", unsafe_allow_html=True)

# Memeriksa keberadaan API Key
if not api_key:
    st.info("👋 Halo! Selamat datang di **AI Dompetku**. Aplikasi ini siap membantu Anda melacak keuangan secara praktis menggunakan kecerdasan Gemini AI.")
    st.warning("🔑 **Silakan masukkan Gemini API Key Anda di sidebar sebelah kiri** untuk memulai menggunakan asisten chatbot pencatatan otomatis.")
    st.markdown("""
    ### Cara mendapatkan Gemini API Key gratis:
    1. Buka [Google AI Studio](https://aistudio.google.com/).
    2. Login dengan Akun Google Anda.
    3. Klik tombol **Get API Key** lalu buat kunci baru.
    4. Salin kuncinya dan masukkan pada kolom di sebelah kiri, atau simpan di file `.env` proyek Anda dengan format: `GEMINI_API_KEY=kunci_anda`.
    """)
    
    # Tampilkan dashboard kosong / demo tanpa AI
    st.markdown("---")
    st.subheader("📊 Contoh Visualisasi Dashboard")
    col1, col2, col3 = st.columns(3)
    col1.metric("Pemasukan", "Rp 0")
    col2.metric("Pengeluaran", "Rp 0")
    col3.metric("Saldo", "Rp 0")
    st.stop()

# Inisialisasi Gemini Client
try:
    client = genai.Client(api_key=api_key)
except Exception as e:
    st.error(f"Gagal menginisialisasi Gemini API Client: {str(e)}")
    st.stop()

# Load summary keuangan terkini
summary = get_financial_summary()
df_transactions = get_all_transactions()

# TAMPILAN DASHBOARD METRIK UTAMA
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(f"""
    <div class="metric-card" style="border-left: 5px solid #10b981;">
        <div class="metric-title">🟢 Total Pemasukan</div>
        <div class="metric-value" style="color: #10b981;">{format_rupiah(summary['income'])}</div>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown(f"""
    <div class="metric-card" style="border-left: 5px solid #ef4444;">
        <div class="metric-title">🔴 Total Pengeluaran</div>
        <div class="metric-value" style="color: #ef4444;">{format_rupiah(summary['expense'])}</div>
    </div>
    """, unsafe_allow_html=True)

with col3:
    balance_color = "#3b82f6" if summary['balance'] >= 0 else "#ef4444"
    st.markdown(f"""
    <div class="metric-card" style="border-left: 5px solid {balance_color};">
        <div class="metric-title">🔵 Saldo Sisa</div>
        <div class="metric-value" style="color: {balance_color};">{format_rupiah(summary['balance'])}</div>
    </div>
    """, unsafe_allow_html=True)

# PEMBAGIAN TAB UTAMA
tab_chat, tab_history, tab_charts = st.tabs([
    "💬 Asisten Chatbot", 
    "📜 Riwayat Transaksi", 
    "📈 Analisis Grafik"
])

# ==================== TAB 1: CHATBOT ====================
with tab_chat:
    st.markdown("### 💬 Tanya Asisten Keuangan")
    st.markdown("Catat transaksi Anda dengan mengetik kalimat natural, contoh: *'Tadi sore beli bakso 25.000'* atau *'Dapat transferan gaji 6.500.000'*.")
    
    # Inisialisasi session state chat history
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant", 
                "content": "Halo! Saya adalah **AI Dompetku**. Saya bisa mencatat pemasukan/pengeluaran secara otomatis dari kalimat Anda. Anda juga bisa menanyakan riwayat keuangan, contoh:\n\n* *'Kemarin saya jajan boba Rp 25.000'* \n* *'Berapa sisa uang saya?'* \n* *'Tampilkan pengeluaran makanan bulan ini.'*"
            }
        ]

    # Render chat messages
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Chat Input
    if user_input := st.chat_input("Ketik pesan Anda di sini..."):
        # Tampilkan pesan user
        with st.chat_message("user"):
            st.markdown(user_input)
        st.session_state.messages.append({"role": "user", "content": user_input})
        
        # Proses respons asisten
        with st.chat_message("assistant"):
            response_container = st.empty()
            with st.spinner("Sedang memproses..."):
                current_date_str = datetime.now().strftime("%Y-%m-%d")
                day_name = datetime.now().strftime("%A")
                indo_days = {
                    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
                    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu"
                }
                current_day = indo_days.get(day_name, day_name)
                
                # Prompt instruksi sistem untuk parser terstruktur
                system_instruction = f"""
                Anda adalah Asisten Keuangan Pribadi AI (Chatbot Pencatatan Keuangan). 
                Tugas utama Anda adalah mengurai kalimat pengguna untuk mencatat transaksi atau menjawab pertanyaan keuangan.
                Hari ini adalah hari {current_day}, tanggal {current_date_str}.
                
                PENTING:
                1. Jika pengguna ingin mencatat transaksi baru (misal: "makan siang beli boba 25k", "dapat bonus gaji 5 juta"):
                   - Set action = "add"
                   - Tentukan type = "income" (untuk pemasukan) atau "expense" (untuk pengeluaran)
                   - Pilih category yang paling sesuai: Makanan & Minuman, Transportasi, Belanja, Gaji, Hiburan, Tagihan, Investasi, Lain-lain.
                   - Tentukan amount (angka bulat/desimal. Ubah singkatan seperti "k" atau "ribu" menjadi ribuan, "jt" menjadi jutaan).
                   - Tulis description singkat (misal: "Boba", "Gaji bulanan").
                   - Tentukan date dalam format YYYY-MM-DD. Jika pengguna menyebut "kemarin" atau "dua hari lalu", hitung tanggalnya relatif terhadap {current_date_str}.
                   - Tulis reply konfirmasi ramah yang menjelaskan transaksi berhasil dicatat.
                   
                2. Jika pengguna menanyakan riwayat keuangan atau bertanya saldo/pengeluaran (misal: "Berapa saldo saya?", "Kemarin habis berapa?"):
                   - Set action = "query"
                   - Set field lainnya (type, category, amount, description, date) ke 'none' atau 0.
                   - reply diisi pembuka singkat. Jawaban sesungguhnya akan dihitung oleh sistem.
                   
                3. Jika pengguna menyapa atau mengobrol umum:
                   - Set action = "chat"
                   - Set field lainnya ke 'none' atau 0.
                   - reply diisi dengan sapaan atau cara penggunaan yang ramah.
                   
                4. Jika pengguna minta menghapus data/reset:
                   - Set action = "reset"
                   - Set field lainnya ke 'none' atau 0.
                   - reply diisi instruksi untuk mengklik tombol 'Reset Semua Data' di sidebar.
                """
                
                try:
                    # Jalankan parsing terstruktur dengan Gemini
                    response = client.models.generate_content(
                        model='gemini-2.5-flash',
                        contents=user_input,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=TransactionParse,
                            system_instruction=system_instruction,
                            temperature=0.1
                        )
                    )
                    
                    # Parse data JSON dari Gemini
                    parsed = json.loads(response.text)
                    action = parsed.get("action", "chat")
                    
                    if action == "add":
                        # Tambahkan transaksi ke SQLite
                        add_transaction(
                            date_str=parsed.get("date"),
                            trans_type=parsed.get("type"),
                            category=parsed.get("category"),
                            amount=parsed.get("amount"),
                            description=parsed.get("description")
                        )
                        reply_content = parsed.get("reply")
                        # Info tambahan format
                        reply_content += f"\n\n**Detail Dicatat:**\n* Jenis: {'Pemasukan 🟢' if parsed.get('type')=='income' else 'Pengeluaran 🔴'}\n* Kategori: {parsed.get('category')}\n* Nominal: {format_rupiah(parsed.get('amount'))}\n* Deskripsi: {parsed.get('description')}\n* Tanggal: {parsed.get('date')}"
                        
                    elif action == "query":
                        # Tarik riwayat transaksi untuk analisis oleh Gemini
                        df_db = get_all_transactions()
                        sum_db = get_financial_summary()
                        
                        history_context = ""
                        if df_db.empty:
                            history_context = "Belum ada transaksi yang tercatat di database."
                        else:
                            history_context = f"""
                            Ringkasan Keuangan:
                            - Total Pemasukan: {format_rupiah(sum_db['income'])}
                            - Total Pengeluaran: {format_rupiah(sum_db['expense'])}
                            - Saldo Sisa: {format_rupiah(sum_db['balance'])}
                            
                            Riwayat 100 Transaksi Terbaru:
                            {df_db.head(100).to_string(index=False)}
                            """
                        
                        # Jalankan model secara bebas untuk merangkum riwayat
                        query_prompt = f"""
                        Anda adalah Asisten Keuangan Pribadi AI. Pengguna menanyakan riwayat keuangan mereka.
                        Berikut adalah riwayat transaksi keuangan pengguna saat ini:
                        
                        {history_context}
                        
                        Pertanyaan pengguna: "{user_input}"
                        Hari ini adalah hari {current_day}, tanggal {current_date_str}.
                        
                        Berikan jawaban yang ramah, ringkas, dan jelaskan angka nominal dalam format Rupiah yang mudah dibaca (misal: Rp 50.000). Jika pengguna bertanya pengeluaran kategori tertentu, saring data di atas dan jumlahkan.
                        """
                        
                        query_response = client.models.generate_content(
                            model='gemini-2.5-flash',
                            contents=query_prompt,
                            config=types.GenerateContentConfig(temperature=0.2)
                        )
                        reply_content = query_response.text
                        
                    elif action == "reset":
                        reply_content = "Untuk menghapus semua data transaksi, silakan klik tombol **🚨 Reset Semua Data** pada sidebar di sebelah kiri Anda."
                    
                    else: # action == "chat" atau lainnya
                        reply_content = parsed.get("reply", "Ada yang bisa saya bantu mengenai pencatatan keuangan Anda?")
                        
                except Exception as e:
                    reply_content = f"Maaf, terjadi kesalahan saat memproses input Anda. Detail error: `{str(e)}`"
                
                # Tampilkan respons asisten
                response_container.markdown(reply_content)
                st.session_state.messages.append({"role": "assistant", "content": reply_content})
                
                # Rerun untuk memperbarui metrik di bagian atas dashboard
                st.rerun()

# ==================== TAB 2: RIWAYAT TRANSAKSI ====================
with tab_history:
    st.markdown("### 📜 Riwayat Transaksi")
    
    if df_transactions.empty:
        st.info("Belum ada data transaksi. Mulailah mencatat melalui chatbot!")
    else:
        # Fitur filter tabel
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            search_query = st.text_input("🔍 Cari deskripsi atau kategori:")
        with col_f2:
            filter_type = st.selectbox("Filter Tipe Transaksi:", ["Semua", "Pemasukan", "Pengeluaran"])
            
        df_filtered = df_transactions.copy()
        
        # Terapkan filter tipe
        if filter_type == "Pemasukan":
            df_filtered = df_filtered[df_filtered["type"] == "income"]
        elif filter_type == "Pengeluaran":
            df_filtered = df_filtered[df_filtered["type"] == "expense"]
            
        # Terapkan filter pencarian
        if search_query:
            df_filtered = df_filtered[
                df_filtered["description"].str.contains(search_query, case=False, na=False) |
                df_filtered["category"].str.contains(search_query, case=False, na=False)
            ]
            
        # Tampilkan DataFrame
        st.markdown("**Daftar Transaksi:**")
        
        # Rapikan visual DataFrame
        df_show = df_filtered.copy()
        if not df_show.empty:
            df_show["Tipe"] = df_show["type"].apply(lambda x: "Pemasukan 🟢" if x == "income" else "Pengeluaran 🔴")
            df_show["Nominal"] = df_show["amount"].apply(format_rupiah)
            df_show = df_show.rename(columns={
                "date": "Tanggal",
                "category": "Kategori",
                "description": "Deskripsi"
            })
            # Tampilkan kolom terpilih
            st.dataframe(
                df_show[["Tanggal", "Tipe", "Kategori", "Deskripsi", "Nominal"]],
                use_container_width=True,
                hide_index=True
            )
            
            # Sesi hapus transaksi individu
            st.markdown("---")
            st.markdown("### 🗑️ Hapus Transaksi Tertentu")
            st.write("Pilih transaksi terakhir yang ingin dihapus:")
            
            # Tampilkan 10 transaksi terakhir dengan tombol hapus
            last_10 = df_transactions.head(10)
            for idx, row in last_10.iterrows():
                col_info, col_del_btn = st.columns([6, 1])
                t_type = "Pemasukan 🟢" if row['type'] == 'income' else 'Pengeluaran 🔴'
                info_text = f"**[{row['date']}]** {t_type} - {row['category']} ({row['description']}): **{format_rupiah(row['amount'])}**"
                col_info.markdown(info_text)
                if col_del_btn.button("Hapus", key=f"del_btn_{row['id']}", use_container_width=True):
                    delete_transaction(row["id"])
                    st.success("Transaksi berhasil dihapus!")
                    st.rerun()
        else:
            st.info("Tidak ada transaksi yang cocok dengan filter pencarian.")

# ==================== TAB 3: ANALISIS GRAFIK ====================
with tab_charts:
    st.markdown("### 📈 Visualisasi & Analisis Keuangan")
    
    if df_transactions.empty:
        st.info("Belum ada data transaksi untuk dianalisis. Mulailah mencatat terlebih dahulu!")
    else:
        # Filter data pengeluaran saja
        df_expense = df_transactions[df_transactions["type"] == "expense"]
        df_income = df_transactions[df_transactions["type"] == "income"]
        
        col_c1, col_c2 = st.columns(2)
        
        with col_c1:
            # Grafik Distribusi Pengeluaran (Pie Chart)
            if not df_expense.empty:
                df_pie = df_expense.groupby("category")["amount"].sum().reset_index()
                fig_pie = px.pie(
                    df_pie,
                    values="amount",
                    names="category",
                    title="Proporsi Pengeluaran Berdasarkan Kategori",
                    hole=0.4,
                    color_discrete_sequence=px.colors.qualitative.Pastel
                )
                fig_pie.update_layout(
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font_color="inherit"
                )
                st.plotly_chart(fig_pie, use_container_width=True)
            else:
                st.info("Belum ada transaksi Pengeluaran untuk membuat pie chart kategori.")
                
        with col_c2:
            # Grafik Pemasukan vs Pengeluaran Harian (Bar Chart)
            # Group by tanggal dan tipe
            df_grouped = df_transactions.groupby(["date", "type"])["amount"].sum().reset_index()
            # Pivot data agar type (income/expense) jadi kolom tersendiri
            df_pivot = df_grouped.pivot(index="date", columns="type", values="amount").fillna(0).reset_index()
            
            # Pastikan kolom income dan expense ada
            if "income" not in df_pivot.columns:
                df_pivot["income"] = 0.0
            if "expense" not in df_pivot.columns:
                df_pivot["expense"] = 0.0
                
            # Urutkan berdasarkan tanggal terlama ke terbaru untuk grafik linimasa
            df_pivot = df_pivot.sort_values("date")
            
            fig_bar = go.Figure()
            fig_bar.add_trace(go.Bar(
                x=df_pivot["date"],
                y=df_pivot["income"],
                name="Pemasukan",
                marker_color="#10b981"
            ))
            fig_bar.add_trace(go.Bar(
                x=df_pivot["date"],
                y=df_pivot["expense"],
                name="Pengeluaran",
                marker_color="#ef4444"
            ))
            
            fig_bar.update_layout(
                barmode="group",
                title="Tren Arus Kas Harian (Pemasukan vs Pengeluaran)",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="inherit",
                xaxis=dict(type='category') # Agar tanggal urut dan rapi
            )
            st.plotly_chart(fig_bar, use_container_width=True)
            
        # Analisis Pola Keuangan Sederhana
        st.markdown("---")
        st.markdown("### 🔍 Wawasan Keuangan Cepat")
        
        # Cari kategori pengeluaran terbesar
        if not df_expense.empty:
            df_cat_sum = df_expense.groupby("category")["amount"].sum()
            top_cat = df_cat_sum.idxmax()
            top_amount = df_cat_sum.max()
            st.markdown(f"⚠️ **Kategori pengeluaran terbesar Anda adalah:** `{top_cat}` dengan total pengeluaran **{format_rupiah(top_amount)}**.")
        else:
            st.markdown("💡 Anda belum memiliki catatan pengeluaran, pertahankan saldo positif Anda!")
            
        # Rasio Pengeluaran terhadap Pemasukan
        if summary['income'] > 0:
            ratio = (summary['expense'] / summary['income']) * 100
            st.markdown(f"📊 **Rasio Pengeluaran Anda:** `{ratio:.1f}%` dari total pemasukan.")
            if ratio > 80:
                st.warning("⚠️ Pengeluaran Anda melebihi 80% dari pemasukan. Disarankan untuk membatasi pengeluaran non-primer.")
            elif ratio > 50:
                st.info("💡 Pengeluaran Anda berada di kisaran 50% - 80% dari pemasukan. Cukup sehat, namun usahakan menabung lebih banyak.")
            else:
                st.success("🟢 Pengeluaran Anda di bawah 50% dari pemasukan. Kinerja keuangan sangat baik dan sehat!")
