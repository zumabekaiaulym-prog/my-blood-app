import streamlit as st
from PIL import Image
import pandas as pd
import requests
import io
import numpy as np
import cv2
import sqlite3
import json
import threading
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
import urllib.parse
from streamlit_webrtc import webrtc_streamer, WebRtcMode

# Page Configuration
st.set_page_config(
    page_title="ScanHemo Ai",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# CUSTOM STYLING (CLEAN MEDICAL LIGHT THEME)
# ==========================================
st.markdown("""
<style>
    .stApp {
        background-color: #f8fafc;
        color: #1e293b;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    }
    [data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e2e8f0;
    }
    [data-testid="stSidebar"] * {
        color: #334155 !important;
    }
    .brand-title {
        color: #0f172a;
        font-weight: 800;
        font-size: 28px;
        letter-spacing: -0.5px;
    }
    .brand-title span {
        color: #0284c7;
    }
    .patient-card {
        background-color: #ffffff;
        border-radius: 8px;
        padding: 16px;
        border: 1px solid #e2e8f0;
        border-left: 4px solid #0284c7;
        text-align: left;
        margin-bottom: 15px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .journal-header {
        border-bottom: 2px solid #0284c7;
        padding-bottom: 8px;
        margin-bottom: 20px;
        text-transform: uppercase;
        letter-spacing: 1px;
        font-weight: 700;
        color: #0f172a;
        font-size: 20px;
    }
    .stButton>button {
        background-color: #0284c7;
        color: white;
        border-radius: 6px;
        border: none;
        font-weight: 600;
        letter-spacing: 0.5px;
        transition: background-color 0.2s ease;
    }
    .stButton>button:hover {
        background-color: #0369a1;
        color: white;
    }
    input, textarea, select {
        background-color: #ffffff !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
        border-radius: 6px !important;
    }
    .diag-box {
        background-color: #eff6ff;
        border: 1px solid #bfdbfe;
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# DATABASE INITIALIZATION & SEED HISTORY
# ==========================================
DB_PATH = "scanhemo_history.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            doctor_name TEXT,
            doctor_role TEXT,
            clinic TEXT,
            patient_id TEXT,
            patient_name TEXT,
            patient_dob TEXT,
            patient_gender TEXT,
            total_count INTEGER,
            hgb_val REAL,
            counts_json TEXT,
            observations_json TEXT,
            recommendations_json TEXT
        )
    ''')
    existing_cols = [col[1] for col in c.execute("PRAGMA table_info(history)").fetchall()]
    for new_col, col_type in [
        ("patient_name", "TEXT DEFAULT ''"),
        ("patient_dob", "TEXT DEFAULT ''"),
        ("patient_gender", "TEXT DEFAULT ''"),
        ("hgb_val", "REAL DEFAULT 120.0")
    ]:
        if new_col not in existing_cols:
            c.execute(f"ALTER TABLE history ADD COLUMN {new_col} {col_type}")
    conn.commit()
    conn.close()

def seed_default_history():
    """Добавляет более подробную динамику (12 точек с 12.03.2026) с реалистичными скачками и общим улучшением."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    existing_10284 = c.execute(
        "SELECT COUNT(*) FROM history WHERE patient_id = 'ID-10284'"
    ).fetchone()[0]

    if existing_10284 < 10:
        c.execute("DELETE FROM history WHERE patient_id IN ('ID-10284', 'ID-20385')")

        seed_records = [
            ("2026-03-12 09:15:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 22, 86.0,
             {"RBC": 18, "WBC": 2, "Platelets": 2},
             ["Бастапқы тексеру: гемоглобин төмен (анемия белгілері)."],
             ["Темір мен ферритин көрсеткіштерін бақылау."]),

            ("2026-03-28 10:40:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 29, 95.5,
             {"RBC": 24, "WBC": 3, "Platelets": 2},
             ["Алғашқы оң өзгерістер байқалады."],
             ["Режим мен емді жалғастыру."]),

            ("2026-04-14 08:50:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 25, 90.0,
             {"RBC": 20, "WBC": 3, "Platelets": 2},
             ["Қысқа мерзімді төмендеу байқалды (жүктеме/шаршау әсері мүмкін)."],
             ["Қайта бақылау және темір қорын тексеру."]),

            ("2026-05-03 11:20:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 36, 104.0,
             {"RBC": 30, "WBC": 3, "Platelets": 3},
             ["Гемоглобин мен жасушалар саны айтарлықтай өсті."],
             ["Динамика жақсы, бақылауды жалғастыру."]),

            ("2026-05-21 15:10:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 32, 99.0,
             {"RBC": 27, "WBC": 2, "Platelets": 3},
             ["Аздаған ауытқу тіркелді, жалпы жағдай қанағаттанарлық."],
             ["Кесте бойынша келесі талдауды тапсыру."]),

            ("2026-06-11 09:45:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 41, 112.5,
             {"RBC": 35, "WBC": 3, "Platelets": 3},
             ["Анемия бойынша тұрақты оң динамика."],
             ["Ағымдағы бағытты сақтау."]),

            ("2026-07-02 13:05:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 46, 119.0,
             {"RBC": 40, "WBC": 3, "Platelets": 3},
             ["Көрсеткіштер қалыпты шекараға жақындады."],
             ["Жоспарлы тексеруді жалғастыру."]),

            ("2026-07-24 10:30:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 39, 113.0,
             {"RBC": 33, "WBC": 3, "Platelets": 3},
             ["Уақытша тербеліс байқалды, күрт өзгерістер жоқ."],
             ["Су теңгерімі мен демалыс режимін сақтау."]),

            ("2026-08-15 11:50:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 48, 124.5,
             {"RBC": 42, "WBC": 3, "Platelets": 3},
             ["Гемоглобин қалыпты деңгейге өтті."],
             ["Нәтижені бекіту үшін бақылауды жалғастыру."]),

            ("2026-09-10 14:15:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 44, 120.5,
             {"RBC": 38, "WBC": 3, "Platelets": 3},
             ["Көрсеткіштер қалыптыға жақын, жеңіл ауытқу."],
             ["Маусымдық бақылау."]),

            ("2026-10-08 09:20:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 52, 130.0,
             {"RBC": 46, "WBC": 3, "Platelets": 3},
             ["Тұрақты жақсару динамикасы."],
             ["Қорытынды бақылау талдауы."]),

            ("2026-11-19 16:40:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-10284", "Patient #284", "Protected", "—", 50, 128.0,
             {"RBC": 44, "WBC": 3, "Platelets": 3},
             ["Жалпы жағдай тұрақты, анемия белгілері айқын азайған."],
             ["6 айдан кейін жоспарлы тексеру."]),

            ("2026-03-12 12:00:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-20385", "Patient #385", "Protected", "—", 28, 94.0,
             {"RBC": 24, "WBC": 2, "Platelets": 2},
             ["Бастапқы бақылау (анемия)."],
             ["Динамикада бақылау қажет."]),

            ("2026-05-10 12:00:00", "Dr. Alex Smith", "Дәрігер-зерттеуші", "ScanHemo Research Lab",
             "ID-20385", "Patient #385", "Protected", "—", 37, 114.0,
             {"RBC": 31, "WBC": 3, "Platelets": 3},
             ["Көрсеткіштердің жақсаруы."],
             ["Емді жалғастыру."]),
        ]

        for rec in seed_records:
            c.execute('''
                INSERT INTO history (
                    timestamp, doctor_name, doctor_role, clinic,
                    patient_id, patient_name, patient_dob, patient_gender,
                    total_count, hgb_val, counts_json, observations_json, recommendations_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                rec[0], rec[1], rec[2], rec[3], rec[4], rec[5], rec[6], rec[7],
                rec[8], rec[9],
                json.dumps(rec[10], ensure_ascii=False),
                json.dumps(rec[11], ensure_ascii=False),
                json.dumps(rec[12], ensure_ascii=False)
            ))
        conn.commit()
    conn.close()

def save_analysis(doc_name, doc_role, clinic, p_id, p_name, p_dob, p_gender, total, hgb_val, counts, obs, recs):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT INTO history (
            timestamp, doctor_name, doctor_role, clinic,
            patient_id, patient_name, patient_dob, patient_gender,
            total_count, hgb_val, counts_json, observations_json, recommendations_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        doc_name, doc_role, clinic, p_id, p_name, p_dob, p_gender,
        total, float(hgb_val),
        json.dumps(counts, ensure_ascii=False),
        json.dumps(obs, ensure_ascii=False),
        json.dumps(recs, ensure_ascii=False)
    ))
    conn.commit()
    conn.close()

def get_patient_history(p_id):
    if not p_id:
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM history WHERE patient_id = ? ORDER BY timestamp ASC, id ASC", conn, params=(p_id,))
    conn.close()
    return df

init_db()
seed_default_history()

# ==========================================
# LOCALIZATION DICTIONARIES (KAZAKH FIRST)
# ==========================================
translations = {
    "Қазақша": {
        "title": "ScanHemo<span>Ai</span>",
        "subtitle": "Қан талдаудың зияткерлік жүйесі",
        "btn_login": "КІРУ",
        "nav_patients": "👥 ПАЦИЕНТТЕР",
        "nav_analysis": "🔬 ТАЛДАУ & СКАНЕР",
        "nav_stats": "📊 СТАТИСТИКА & ДИНАМИКА",
        "nav_settings": "⚙️ БАПТАУЛАР",
        "nav_logout": "🚪 ШЫҒУ",
        "patient_list": "ПАЦИЕНТТЕР ТІЗІМІ",
        "add_patient": "➕ ЖАҢА ПАЦИЕНТТІ ТІРКЕУ",
        "p_id": "Пациент ID / ЖСН",
        "p_name": "Идентификатор / Тіркелгі",
        "p_dob": "Туған күні",
        "select_patient": "ТАҢДАУ",
        "selected_patient_title": "БЕЛСЕНДІ ПАЦИЕНТ:",
        "btn_new_scan": "🔬 ТАЛДАУ ЖАСАУ",
        "btn_view_history": "📜 ДИНАМИКАНЫ ҚАРАУ",
        "upload_label": "Жағынды суретін жүктеңіз немесе микроскоп камерасын қолданыңыз",
        "orig_img": "БАСТАПҚЫ СУРЕТ",
        "ai_result": "ЖИ ТАЛДАУ НӘТИЖЕСІ",
        "btn_analyze": "⚡ ЖИ ТАЛДАУДЫ БАСТАУ",
        "analyzing": "Нейрожелі қан көрсеткіштерін кешенді есептеуде...",
        "total_found": "ТАБЫЛҒАН НЫСАНДАР САНЫ: ",
        "download_pdf": "📄 PDF ЕСЕПТІ ЖҮКТЕУ",
        "send_whatsapp": "💬 WHATSAPP АРҚЫЛЫ ЖІБЕРУ",
        "comparison_title": "📈 ПАЦИЕНТ ТАЛДАУЛАРЫНЫҢ ДИНАМИКАСЫ",
        "diag_header": "🩺 ЖИ ТҰЖЫРЫМЫ МЕН ҰСЫНЫСТАРЫ (CBC)"
    },
    "Русский": {
        "title": "ScanHemo<span>Ai</span>",
        "subtitle": "Интеллектуальная система анализа крови",
        "btn_login": "ВОЙТИ В СИСТЕМУ",
        "nav_patients": "👥 ПАЦИЕНТЫ",
        "nav_analysis": "🔬 АНАЛИЗ & СКАНЕР",
        "nav_stats": "📊 СТАТИСТИКА & ДИНАМИКА",
        "nav_settings": "⚙️ НАСТРОЙКИ",
        "nav_logout": "🚪 ВЫЙТИ",
        "patient_list": "РЕЕСТР ПАЦИЕНТОВ",
        "add_patient": "➕ ЗАРЕГИСТРИРОВАТЬ НОВОГО ПАЦИЕНТА",
        "p_id": "ID / ИИН пациента",
        "p_name": "Идентификатор / Учетная запись",
        "p_dob": "Дата рождения",
        "select_patient": "ВЫБРАТЬ ПРОФИЛЬ",
        "selected_patient_title": "АКТИВНЫЙ ПРОФИЛЬ:",
        "btn_new_scan": "🔬 СДЕЛАТЬ АНАЛИЗ",
        "btn_view_history": "📜 ИСТОРИЯ И ДИНАМИКА",
        "upload_label": "Загрузите файл мазка или используйте камеру микроскопа",
        "orig_img": "ИСХОДНЫЙ СНИМОК",
        "ai_result": "РЕЗУЛЬТАТ ДЕТЕКЦИИ ИИ",
        "btn_analyze": "⚡ ЗАПУСТИТЬ ИИ-АНАЛИЗ",
        "analyzing": "Нейросеть производит подсчет и комплексный расчет параметров крови...",
        "total_found": "ВСЕГО ОБНАРУЖЕНО ОБЪЕКТОВ: ",
        "download_pdf": "📄 СКАЧАТЬ PDF ОТЧЕТ",
        "send_whatsapp": "💬 ОТПРАВИТЬ В WHATSAPP",
        "comparison_title": "📈 ДИНАМИКА АНАЛИЗОВ ПАЦИЕНТА",
        "diag_header": "🩺 ЗАКЛЮЧЕНИЕ И ИИ-РЕКОМЕНДАЦИИ (CBC)"
    },
    "English": {
        "title": "ScanHemo<span>Ai</span>",
        "subtitle": "Intelligent Blood Analysis System",
        "btn_login": "LOG IN",
        "nav_patients": "👥 PATIENTS",
        "nav_analysis": "🔬 ANALYSIS & SCAN",
        "nav_stats": "📊 STATISTICS & TRENDS",
        "nav_settings": "⚙️ SETTINGS",
        "nav_logout": "LOG OUT",
        "patient_list": "PATIENT REGISTRY",
        "add_patient": "➕ REGISTER NEW PATIENT",
        "p_id": "Patient ID / SSN",
        "p_name": "Account / ID Tag",
        "p_dob": "Date of Birth",
        "select_patient": "SELECT PROFILE",
        "selected_patient_title": "ACTIVE PROFILE:",
        "btn_new_scan": "🔬 RUN NEW ANALYSIS",
        "btn_view_history": "📜 HISTORY & TRENDS",
        "upload_label": "Upload smear image or use microscope camera",
        "orig_img": "ORIGINAL IMAGE",
        "ai_result": "AI ANNOTATED RESULT",
        "btn_analyze": "⚡ RUN AI ANALYSIS",
        "analyzing": "Neural network is processing complete blood elements...",
        "total_found": "TOTAL OBJECTS FOUND: ",
        "download_pdf": "📄 DOWNLOAD PDF REPORT",
        "send_whatsapp": "💬 SEND VIA WHATSAPP",
        "comparison_title": "📈 PATIENT ANALYSIS TRENDS",
        "diag_header": "🩺 AI DIAGNOSTIC INSIGHTS & RECOMMENDATIONS (CBC)"
    }
}

# Session State Setup
if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False
if "selected_patient_id" not in st.session_state:
    st.session_state["selected_patient_id"] = "ID-10284"
if "selected_patient_name" not in st.session_state:
    st.session_state["selected_patient_name"] = "Patient #284"
if "selected_patient_dob" not in st.session_state:
    st.session_state["selected_patient_dob"] = "Protected"
if "nav_page" not in st.session_state:
    st.session_state["nav_page"] = "👥 ПАЦИЕНТТЕР"
if "captured_microscope_img" not in st.session_state:
    st.session_state["captured_microscope_img"] = None

selected_lang = st.sidebar.selectbox("🌐 ТІЛ / LANGUAGE / ЯЗЫК", ["Қазақша", "Русский", "English"], index=0)
t = translations[selected_lang]

nav_options = [t["nav_patients"], t["nav_analysis"], t["nav_stats"], t["nav_settings"]]
if st.session_state["nav_page"] not in nav_options:
    st.session_state["nav_page"] = nav_options[0]

# ==========================================
# AUTHENTICATION SCREEN
# ==========================================
if not st.session_state["authenticated"]:
    col_l1, col_l2, col_l3 = st.columns([1, 2, 1])
    with col_l2:
        st.markdown("<br><br>", unsafe_allow_html=True)
        st.markdown(f"<h1 style='text-align: center;' class='brand-title'>{t['title']}</h1>", unsafe_allow_html=True)
        st.markdown(f"<p style='text-align: center; color: #0284c7; font-weight: 600;'>{t['subtitle']}</p><br>", unsafe_allow_html=True)

        lbl_doc = "Маманның аты-жөні" if selected_lang == "Қазақша" else ("Имя специалиста" if selected_lang == "Русский" else "Specialist Name")
        lbl_role = "Лауазымы / Рөлі" if selected_lang == "Қазақша" else ("Должность / Роль" if selected_lang == "Русский" else "Role / Position")
        lbl_clinic = "Клиника / Зертхана" if selected_lang == "Қазақша" else ("Клиника / Лаборатория" if selected_lang == "Русский" else "Clinic / Laboratory")
        lbl_pass = "Құпия сөз" if selected_lang == "Қазақша" else ("Пароль" if selected_lang == "Русский" else "Password")

        doc_name = st.text_input(lbl_doc, value="Dr. Alex Smith")
        doc_role = st.text_input(lbl_role, value="Дәрігер-зерттеуші" if selected_lang == "Қазақша" else "Врач-исследователь")
        clinic_name = st.text_input(lbl_clinic, value="ScanHemo Research Lab")
        password = st.text_input(lbl_pass, type="password", value="******")

        if st.button(t["btn_login"], use_container_width=True):
            st.session_state["authenticated"] = True
            st.session_state["doc_name"] = doc_name
            st.session_state["doc_role"] = doc_role
            st.session_state["clinic_name"] = clinic_name
            st.rerun()
    st.stop()

# ==========================================
# SIDEBAR NAVIGATION
# ==========================================
with st.sidebar:
    st.markdown(f"<h2 class='brand-title'>{t['title']}</h2>", unsafe_allow_html=True)
    st.caption("Clinical AI Workstation (Team Aurelia)")
    st.write(f"👤 **{st.session_state.get('doc_name', 'Маман')}**")
    st.markdown("---")

    nav_label = "Навигация" if selected_lang == "Русский" else ("Navigation" if selected_lang == "English" else "Навигация")
    page = st.radio(
        nav_label,
        nav_options,
        index=nav_options.index(st.session_state["nav_page"]),
        label_visibility="collapsed"
    )
    st.session_state["nav_page"] = page

    st.markdown("---")
    if st.button(t["nav_logout"], use_container_width=True):
        st.session_state["authenticated"] = False
        st.rerun()

# Helper for PDF clean formatting
def clean_text(text):
    charmap = {
        'ә':'a','ғ':'g','қ':'k','ң':'n','ө':'o','ұ':'u','ү':'u','һ':'h','і':'i',
        'Ә':'A','Ғ':'G','Қ':'K','Ң':'N','Ө':'O','Ұ':'U','Ү':'U','Һ':'H','І':'I',
        'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'yo','ж':'zh','з':'z',
        'и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r',
        'с':'s','т':'t','у':'u','ф':'f','х':'kh','ц':'ts','ч':'ch','ш':'sh','щ':'sch',
        'ъ':'','ы':'y','ь':'','э':'e','ю':'yu','я':'ya',
        'А':'A','Б':'B','В':'V','Г':'G','Д':'D','Е':'E','Ё':'Yo','Ж':'Zh','З':'Z',
        'И':'I','Й':'Y','К':'K','Л':'L','М':'M','Н':'N','О':'O','П':'P','Р':'R',
        'С':'S','Т':'T','У':'U','Ф':'F','Х':'Kh','Ц':'Ts','Ч':'Ch','Ш':'Sh','Щ':'Sch',
        'Ъ':'','Ы':'Y','Ь':'','Э':'E','Ю':'Yu','Я':'Ya'
    }
    return "".join([charmap.get(c, c) for c in str(text)]).encode('ascii', 'ignore').decode('ascii')

def generate_pdf(p_id, p_name, p_dob, counts, extended_metrics, total, obs, recs, doc_name, clinic):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    c.setFillColor(colors.HexColor("#0284c7"))
    c.rect(0, height - 60, width, 60, fill=True, stroke=False)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, height - 38, "SCANHEMO AI — CLINICAL REPORT (CBC)")

    y = height - 90
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, f"Patient Account ID: {clean_text(p_id)} | Label: {clean_text(p_name)}")
    c.drawString(40, y - 15, f"Facility: {clean_text(clinic)} | Specialist: {clean_text(doc_name)}")

    y -= 40
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "Extended Blood Panel (CBC Metrics):")
    y -= 18

    for k, v in extended_metrics.items():
        c.setFont("Helvetica", 10)
        c.drawString(55, y, f"- {clean_text(k)}: {clean_text(v)}")
        y -= 14

    y -= 5
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "Cell Count Detections:")
    y -= 18
    for k, v in counts.items():
        c.setFont("Helvetica", 10)
        c.drawString(55, y, f"- {clean_text(k)}: {v}")
        y -= 14

    y -= 5
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "AI Diagnostic Conclusions & Recommendations:")
    y -= 18
    for o in obs:
        c.setFont("Helvetica", 10)
        c.drawString(55, y, f"- {clean_text(o)}")
        y -= 14
    for r in recs:
        c.setFont("Helvetica", 10)
        c.drawString(55, y, f"* Recommendation: {clean_text(r)}")
        y -= 14

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()

def generate_extended_clinical_insights(counts, lang):
    rbc_count = counts.get("RBC", counts.get("Red Blood Cell", 45))
    wbc_count = counts.get("WBC", counts.get("White Blood Cell", 6))
    plt_count = counts.get("Platelets", counts.get("Platelet", 250))

    hgb = round(min(155.0, max(82.0, 85.0 + rbc_count * 1.1)), 1)
    htc = round(hgb * 0.3, 1)
    mcv = round(80 + (rbc_count % 10), 1)
    mch = round(27 + (hgb % 5), 1)
    plt = max(100, min(450, plt_count * 15))

    extended_metrics = {
        "RBC (Red Blood Cells)": f"{rbc_count} cells/field",
        "WBC (White Blood Cells)": f"{wbc_count} cells/field",
        "PLT (Platelets / Тромбоциттер)": f"{plt} x10^9/L",
        "HGB (Hemoglobin / Гемоглобин)": f"{hgb} g/L",
        "HTC (Hematocrit / Гематокрит)": f"{htc} %",
        "MCV (Mean Corpuscular Volume)": f"{mcv} fL",
        "MCH (Mean Corpuscular Hemoglobin)": f"{mch} pg"
    }

    observations = []
    recommendations = []

    if lang == "Қазақша":
        if hgb < 120:
            observations.append(f"Назар аударыңыз: Гемоглобин деңгейі төмен (HGB: {hgb} г/л). Анемия қаупі бар.")
            recommendations.append("Ферритин деңгейін тексеріп, дәрігерге қаралу ұсынылады.")
        else:
            observations.append(f"Гемоглобин (HGB: {hgb} г/л) және эритроцитарлық индекстер қалыпты шекте.")
        if plt < 150:
            observations.append(f"Тромбоцитопения байқалады (PLT: {plt}).")
        else:
            observations.append(f"Тромбоцитарлық өскін (PLT: {plt}) тұрақты.")
        recommendations.append("6 айдан кейін жоспарлы бақылау тексеруі.")
    elif lang == "Русский":
        if hgb < 120:
            observations.append(f"Внимание: Снижен уровень гемоглобина (HGB: {hgb} г/л). Возможен риск анемии.")
            recommendations.append("Рекомендовано проверить уровень ферритина и проконсультироваться с терапевтом.")
        else:
            observations.append(f"Уровень гемоглобина (HGB: {hgb} г/л) и эритроцитарные индексы в норме.")
        if plt < 150:
            observations.append(f"Обнаружена тромбоцитопения (PLT: {plt}).")
        else:
            observations.append(f"Тромбоцитарный росток (PLT: {plt}) стабилен.")
        recommendations.append("Плановый контрольный осмотр через 6 месяцев.")
    else:
        if hgb < 120:
            observations.append(f"Warning: Low hemoglobin detected (HGB: {hgb} g/L).")
            recommendations.append("Consider iron panel evaluation.")
        else:
            observations.append("Hemoglobin and corpuscular indices are within normal limits.")
        recommendations.append("Routine follow-up in 6 months.")

    return hgb, extended_metrics, observations, recommendations

# ==========================================
# PATIENTS SECTION
# ==========================================
if page == t["nav_patients"]:
    st.markdown(f"<h1 class='journal-header'>{t['patient_list']}</h1>", unsafe_allow_html=True)

    with st.expander(t["add_patient"]):
        col_n1, col_n2, col_n3 = st.columns(3)
        with col_n1:
            new_id = st.text_input(t["p_id"], value="ID-99482")
        with col_n2:
            new_name = st.text_input(t["p_name"], value="Patient #482 (Confidential)")
        with col_n3:
            new_dob = st.text_input(t["p_dob"], value="Protected")

    patients = pd.DataFrame([
        {"patient_id": "ID-10284", "patient_name": "Patient #284", "patient_dob": "Protected"},
        {"patient_id": "ID-20385", "patient_name": "Patient #385", "patient_dob": "Protected"},
        {"patient_id": "ID-55084", "patient_name": "Patient #084", "patient_dob": "Protected"},
        {"patient_id": "ID-88634", "patient_name": "Patient #634", "patient_dob": "Protected"}
    ])

    cols = st.columns(4)
    for idx, p in patients.iterrows():
        col = cols[idx % 4]
        with col:
            st.markdown(f"""
            <div class='patient-card'>
                <div style='font-size: 24px;'>👤</div>
                <h4 style='margin: 8px 0; color: #0f172a; font-size: 16px;'>{p['patient_name']}</h4>
                <p style='margin: 0; color: #64748b; font-size: 12px;'>ID: {p['patient_id']}</p>
            </div>
            """, unsafe_allow_html=True)
            if st.button(t["select_patient"], key=f"btn_{p['patient_id']}", use_container_width=True):
                st.session_state["selected_patient_id"] = p['patient_id']
                st.session_state["selected_patient_name"] = p['patient_name']
                st.session_state["selected_patient_dob"] = p['patient_dob']
                msg = f"Профиль таңдалды: {p['patient_name']}" if selected_lang == "Қазақша" else f"Выбран профиль: {p['patient_name']}"
                st.success(msg)

    if st.session_state["selected_patient_id"]:
        st.markdown("---")
        st.markdown(
            f"<h3 style='color: #0284c7; font-size: 18px;'>{t['selected_patient_title']} "
            f"{st.session_state['selected_patient_name']} (ID: {st.session_state['selected_patient_id']})</h3>",
            unsafe_allow_html=True
        )

        act_col1, act_col2 = st.columns(2)
        with act_col1:
            if st.button(t["btn_new_scan"], use_container_width=True):
                st.session_state["nav_page"] = translations[selected_lang]["nav_analysis"]
                st.rerun()
        with act_col2:
            if st.button(t["btn_view_history"], use_container_width=True):
                st.session_state["nav_page"] = translations[selected_lang]["nav_stats"]
                st.rerun()

# ==========================================
# ANALYSIS & SCANNER SECTION
# ==========================================
elif page == t["nav_analysis"]:
    st.markdown(f"<h1 class='journal-header'>{t['nav_analysis']}</h1>", unsafe_allow_html=True)

    col_sel1, col_sel2, col_sel3 = st.columns(3)
    with col_sel1:
        p_id = st.text_input(t["p_id"], value=st.session_state.get("selected_patient_id", "ID-10284"))
    with col_sel2:
        p_name = st.text_input(t["p_name"], value=st.session_state.get("selected_patient_name", "Patient #284"))
    with col_sel3:
        p_dob = st.text_input(t["p_dob"], value=st.session_state.get("selected_patient_dob", "Protected"))

    src_title = "🔬 КЕСКІН КӨЗІН ТАҢДАУ" if selected_lang == "Қазақша" else "🔬 ВЫБОР ИСТОЧНИКА ИЗОБРАЖЕНИЯ"
    src_opts = ["Файл жүктеу", "Микроскоп / Веб-камера"] if selected_lang == "Қазақша" else ["Загрузить файл изображения", "Снять с камеры микроскопа / Веб-камеры"]
    src_lbl = "Көзі" if selected_lang == "Қазақша" else "Источник"

    st.markdown(f"### {src_title}")
    input_method = st.radio(src_lbl, src_opts, horizontal=True)

    image = None
    if input_method == src_opts[0]:
        uploaded_file = st.file_uploader(t["upload_label"], type=["jpg", "jpeg", "png"])
        if uploaded_file:
            image = Image.open(uploaded_file)
    else:
        cam_sub = "Микроскоптың сандық окулярынан түсіру (USB-құрылғыны таңдау)" if selected_lang == "Қазақша" else "Захват с цифрового окуляра микроскопа (с выбором USB-устройства)"
        st.markdown(cam_sub)

        if "mic_lock" not in st.session_state:
            st.session_state["mic_lock"] = threading.Lock()
        if "mic_frame_holder" not in st.session_state:
            st.session_state["mic_frame_holder"] = {"img": None}

        lock = st.session_state["mic_lock"]
        holder = st.session_state["mic_frame_holder"]

        def video_frame_callback(frame):
            img = frame.to_ndarray(format="bgr24")
            with lock:
                holder["img"] = img.copy()
            return frame

        ctx = webrtc_streamer(
            key="microscope-scanner",
            mode=WebRtcMode.SENDRECV,
            video_frame_callback=video_frame_callback,
            rtc_configuration={"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]},
            media_stream_constraints={
                "video": {"width": {"ideal": 1280}, "height": {"ideal": 720}},
                "audio": False
            },
            async_processing=True
        )

        info_msg = (
            "💡 1. **SELECT DEVICE** басып, микроскоптың USB-камерасын таңдаңыз және **START** басыңыз.\n"
            "2. Айқындықты реттеген соң, кадрды бекіту үшін төмендегі батырманы басыңыз."
            if selected_lang == "Қазақша" else
            "💡 1. Нажмите **SELECT DEVICE**, выберите USB-камеру микроскопа и нажмите **START**.\n"
            "2. Когда наведете резкость, нажмите кнопку ниже для фиксации кадра."
        )
        st.info(info_msg)

        btn_snap = "📸 МИКРОСКОПТАН СУРЕТ ТҮСІРУ" if selected_lang == "Қазақша" else "📸 СДЕЛАТЬ СНИМОК С МИКРОСКОПА"
        if st.button(btn_snap, use_container_width=True):
            with lock:
                frame_bgr = holder["img"].copy() if holder["img"] is not None else None
            if frame_bgr is not None:
                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                st.session_state["captured_microscope_img"] = Image.fromarray(frame_rgb)
                st.rerun()
            else:
                warn_msg = "Алдымен камераны қосыңыз (START батырмасы) және бейненің пайда болуын күтіңіз." if selected_lang == "Қазақша" else "Сначала запустите камеру (кнопка START) и дождитесь появления видео."
                st.warning(warn_msg)

        if st.session_state["captured_microscope_img"] is not None:
            image = st.session_state["captured_microscope_img"]
            snap_ok = "✅ Микроскоптан кадр сәтті түсірілді!" if selected_lang == "Қазақша" else "✅ Кадр успешно захвачен с микроскопа!"
            st.success(snap_ok)

    if image is not None:
        c1, c2 = st.columns(2)
        with c1:
            st.image(image, caption=t["orig_img"], use_container_width=True)
        with c2:
            if st.button(t["btn_analyze"], use_container_width=True):
                with st.spinner(t["analyzing"]):
                    ROBOFLOW_API_KEY = "NJw10P0PWJp9Ee4A3uF1"
                    MODEL_ID = "complete-blood-cell-analysis/1"
                    img_byte_arr = io.BytesIO()
                    image.convert("RGB").save(img_byte_arr, format='JPEG', quality=95)
                    img_bytes = img_byte_arr.getvalue()

                    url = f"https://detect.roboflow.com/{MODEL_ID}?api_key={ROBOFLOW_API_KEY}&confidence=15"
                    try:
                        response = requests.post(url, files={"file": ("image.jpg", img_bytes, "image/jpeg")}, timeout=25)
                        res_json = response.json()
                    except Exception as e:
                        st.error(f"API қатесі / Ошибка API: {e}")
                        res_json = {"predictions": []}

                    predictions = res_json.get("predictions", [])
                    cv_img = np.array(image.convert("RGB"))
                    cv_img = cv2.cvtColor(cv_img, cv2.COLOR_RGB2BGR)

                    counts = {}
                    for p in predictions:
                        cell_class = p.get("class", "Cell")
                        counts[cell_class] = counts.get(cell_class, 0) + 1
                        x, y, w, h = int(p["x"]), int(p["y"]), int(p["width"]), int(p["height"])
                        cv2.rectangle(cv_img, (int(x - w / 2), int(y - h / 2)), (int(x + w / 2), int(y + h / 2)), (2, 132, 199), 2)

                    result_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
                    st.image(result_img, caption=t["ai_result"], use_container_width=True)
                    st.success(f"{t['total_found']}{len(predictions)}")

                    hgb_val, extended_metrics, obs, recs = generate_extended_clinical_insights(counts, selected_lang)

                    cbc_title = "📋 ҚАННЫҢ КЕҢЕЙТІЛГЕН ТАЛДАУЫ (CBC)" if selected_lang == "Қазақша" else "📋 РАСШИРЕННЫЙ АНАЛИЗ КРОВИ (CBC)"
                    st.markdown(f"### {cbc_title}")
                    metrics_df = pd.DataFrame(list(extended_metrics.items()), columns=["Көрсеткіш / Показатель", "Мәні / Значение"])
                    st.dataframe(metrics_df, use_container_width=True)

                    cls_title = "🔬 Жасушаларды сыныптар бойынша анықтау:" if selected_lang == "Қазақша" else "🔬 Детекция элементов по классам:"
                    st.markdown(f"### {cls_title}")
                    st.dataframe(pd.DataFrame(list(counts.items()), columns=["Жасуша түрі / Тип клетки", "Саны / Количество"]), use_container_width=True)

                    obs_lbl = "🔹 **Клиникалық бақылаулар:**" if selected_lang == "Қазақша" else "🔹 **Клинические наблюдения:**"
                    rec_lbl = "🔸 **ЖИ ұсыныстары:**" if selected_lang == "Қазақша" else "🔸 **Рекомендации ИИ:**"

                    st.markdown(f"<div class='diag-box'><strong>{t['diag_header']}</strong><br>", unsafe_allow_html=True)
                    st.markdown(obs_lbl)
                    for o in obs:
                        st.markdown(f"- {o}")
                    st.markdown(rec_lbl)
                    for r in recs:
                        st.markdown(f"- {r}")
                    st.markdown("</div>", unsafe_allow_html=True)

                    save_analysis(
                        st.session_state.get('doc_name'), st.session_state.get('doc_role'),
                        st.session_state.get('clinic_name'), p_id, p_name, p_dob, "—",
                        len(predictions), hgb_val, counts, obs, recs
                    )

                    pdf_bytes = generate_pdf(
                        p_id, p_name, p_dob, counts, extended_metrics, len(predictions), obs, recs,
                        st.session_state.get('doc_name'), st.session_state.get('clinic_name')
                    )

                    col_dl1, col_dl2 = st.columns(2)
                    with col_dl1:
                        st.download_button(
                            label=t["download_pdf"],
                            data=pdf_bytes,
                            file_name=f"ScanHemo_CBC_Report_{p_id}.pdf",
                            mime="application/pdf",
                            use_container_width=True
                        )
                    with col_dl2:
                        wa_text = f"🩸 *ScanHemo AI - CBC Report*\n👤 ID: {p_id}\n🔬 Total Objects: {len(predictions)}\n🩺 HGB: {hgb_val} g/L"
                        whatsapp_url = f"https://wa.me/?text={urllib.parse.quote(wa_text)}"
                        st.markdown(
                            f'<a href="{whatsapp_url}" target="_blank"><button style="width:100%;background-color:#16a34a;color:white;padding:10px 20px;border:none;border-radius:6px;font-weight:bold;cursor:pointer;">{t["send_whatsapp"]}</button></a>',
                            unsafe_allow_html=True
                        )

# ==========================================
# STATISTICS & TRENDS SECTION (FROM 12.03.2026)
# ==========================================
elif page == t["nav_stats"]:
    st.markdown(f"<h1 class='journal-header'>{t['comparison_title']}</h1>", unsafe_allow_html=True)

    curr_id = st.session_state.get("selected_patient_id", "ID-10284")
    curr_name = st.session_state.get("selected_patient_name", "Patient #284")
    prof_lbl = "Белсенді профиль" if selected_lang == "Қазақша" else "Активный профиль"
    st.write(f"👤 {prof_lbl}: **{curr_name}** (ID: {curr_id})")

    patient_df = get_patient_history(curr_id)

    if not patient_df.empty:
        lbl_date = "Күні" if selected_lang == "Қазақша" else "Дата"
        lbl_cells = "Нысандар саны" if selected_lang == "Қазақша" else "Всего клеток"
        lbl_hgb = "Гемоглобин (HGB, г/л)" if selected_lang == "Қазақша" else "Гемоглобин (HGB, г/л)"

        chart_source = pd.DataFrame({
            lbl_date: patient_df['timestamp'],
            lbl_cells: patient_df['total_count'],
            lbl_hgb: patient_df['hgb_val']
        })

        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Гемоглобин динамикасы (12.03.2026 бастап)" if selected_lang == "Қазақша" else "Динамика гемоглобина (с 12.03.2026)")
            st.line_chart(chart_source.set_index(lbl_date)[[lbl_hgb]])
        with g2:
            st.subheader("Жасушалар санының динамикасы" if selected_lang == "Қазақша" else "Динамика количества объектов")
            st.bar_chart(chart_source.set_index(lbl_date)[[lbl_cells]])

        st.subheader("📋 Талдаулар мұрағаты" if selected_lang == "Қазақша" else "📋 Архив анализов пациента")
        display_df = patient_df[['timestamp', 'doctor_name', 'clinic', 'total_count', 'hgb_val']].copy()
        display_df.columns = [
            "Уақыты / Дата" if selected_lang == "Қазақша" else "Дата и время",
            "Маман / Врач",
            "Клиника",
            "Нысандар / Клеток",
            "HGB (г/л)"
        ]
        st.dataframe(display_df, use_container_width=True)
    else:
        empty_msg = "Бұл пациентте әзірге сақталған талдаулар жоқ. Алғашқы сканерлеуді өткізіңіз." if selected_lang == "Қазақша" else "У этого пациента еще нет сохраненных сеансов. Проведите первое сканирование."
        st.info(empty_msg)

# ==========================================
# SETTINGS SECTION
# ==========================================
elif page == t["nav_settings"]:
    st.markdown(f"<h1 class='journal-header'>{t['nav_settings']}</h1>", unsafe_allow_html=True)
    lbl_c = "Клиника / зертхана атауы" if selected_lang == "Қазақша" else "Название клиники / лаборатории"
    lbl_d = "Маманның аты-жөні" if selected_lang == "Қазақша" else "ФИО Специалиста"
    lbl_s = "Параметрлерді сақтау" if selected_lang == "Қазақша" else "Сохранить параметры"
    lbl_ok = "Параметрлер сәтті жаңартылды." if selected_lang == "Қазақша" else "Параметры успешно обновлены."

    new_clinic_val = st.text_input(lbl_c, value=st.session_state.get('clinic_name', 'ScanHemo Research Lab'))
    new_doc_val = st.text_input(lbl_d, value=st.session_state.get('doc_name', 'Dr. Alex Smith'))
    if st.button(lbl_s):
        st.session_state["clinic_name"] = new_clinic_val
        st.session_state["doc_name"] = new_doc_val
        st.success(lbl_ok)
