# C:\CosmoCode\app.py
import streamlit as st
from supabase import create_client, Client
import os
from dotenv import load_dotenv
from datetime import date
from streamlit_calendar import calendar
from openai import OpenAI
import json

load_dotenv()

# --- CONFIG ---
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    st.error("Config manquante.")
    st.stop()

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
client_ai = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

st.set_page_config(page_title="Mon Agenda Intelligent", layout="wide")
st.title("🚀 Mon Agenda Intelligent")

if "user" not in st.session_state:
    st.session_state.user = None
if "note_active" not in st.session_state:
    st.session_state.note_active = None
# Cache pour la citation pour ne pas la recharger à chaque clic
if "quote" not in st.session_state:
    st.session_state.quote = ""


# --- FONCTIONS IA ---
def get_motivation():
    if not client_ai:
        return "Passez une excellente journée !"
    try:
        resp = client_ai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "user",
                    "content": "Donne-moi une citation courte et très motivante pour la productivité (max 15 mots).",
                }
            ],
        )
        return resp.choices[0].message.content
    except:
        return "L'action est la clé fondamentale de tout succès."


def analyser_tache_ia(texte):
    if not client_ai:
        return None, None
    try:
        date_jour = date.today().isoformat()
        prompt = f"Nous sommes le {date_jour}. Extrais sujet et date (YYYY-MM-DD) de : '{texte}'. JSON uniquement: {{'sujet': '...', 'date': '...'}}"
        resp = client_ai.chat.completions.create(
            model="gpt-4o-mini", messages=[{"role": "user", "content": prompt}]
        )
        data = json.loads(resp.choices[0].message.content)
        return data.get("sujet"), data.get("date")
    except:
        return None, None


def ameliorer_texte_ia(texte, action):
    if not client_ai:
        return texte
    prompt = (
        "Corrige et améliore ce texte."
        if action == "correction"
        else "Fais un résumé structuré."
    )
    try:
        resp = client_ai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": texte},
            ],
        )
        return resp.choices[0].message.content
    except:
        return texte


# --- AUTH ---
def sign_in(email, password):
    try:
        res = supabase.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        if res.user:
            st.session_state.user = res.user
            # On génère une nouvelle citation à la connexion
            st.session_state.quote = get_motivation()
    except:
        st.error("Erreur connexion")


def sign_out():
    supabase.auth.sign_out()
    st.session_state.user = None
    st.rerun()


# --- APP ---
if st.session_state.user:
    with st.sidebar:
        st.write(f"👤 {st.session_state.user.email}")
        if st.button("Déconnexion"):
            sign_out()

    # --- DONNÉES GLOBALES ---
    try:
        tasks = (
            supabase.table("tasks")
            .select("*")
            .eq("user_email", st.session_state.user.email)
            .execute()
            .data
        )
    except:
        tasks = []

    # Navigation
    tab_home, tab1, tab2, tab3 = st.tabs(
        ["🏠 Accueil", "✅ Tâches", "📅 Calendrier", "📝 Notes"]
    )

    # --- TAB 0: DASHBOARD (ACCUEIL) ---
    with tab_home:
        # 1. En-tête avec Citation
        st.header(f"Bonjour !")
        if st.session_state.quote:
            st.info(f"💡 *{st.session_state.quote}*")

        st.divider()

        # 2. Métriques (KPIs)
        nb_pending = len([t for t in tasks if not t["is_complete"]])
        nb_done = len([t for t in tasks if t["is_complete"]])

        col_kpi1, col_kpi2, col_kpi3 = st.columns(3)
        col_kpi1.metric("À faire", nb_pending, delta_color="inverse")
        col_kpi2.metric("Terminées", nb_done, delta_color="normal")
        col_kpi3.metric("Total", len(tasks))

        st.divider()

        # 3. Focus du jour
        st.subheader("🔥 Urgences du jour")
        today_str = date.today().isoformat()
        todays_tasks = [
            t for t in tasks if t["due_date"] == today_str and not t["is_complete"]
        ]

        if not todays_tasks:
            st.success("Rien de prévu pour aujourd'hui. Vous êtes à jour ! 🎉")
        else:
            for t in todays_tasks:
                st.warning(f"URGENT : {t['content']}")

    # --- TAB 1: TÂCHES ---
    with tab1:
        st.subheader("✨ Assistant Rapide")
        c1, c2 = st.columns([4, 1])
        txt_ia = c1.text_input("Ex: 'Dentiste demain à 9h'", key="ia_input")
        if c2.button("Ajouter") and txt_ia:
            sujet, d = analyser_tache_ia(txt_ia)
            if sujet:
                supabase.table("tasks").insert(
                    {
                        "user_email": st.session_state.user.email,
                        "content": sujet,
                        "due_date": d,
                    }
                ).execute()
                st.rerun()

        st.divider()
        for t in sorted(tasks, key=lambda x: x["due_date"] or "9999"):
            c1, c2, c3 = st.columns([1, 0.5, 4])
            c1.caption(f"📅 {t['due_date']}")
            done = c2.checkbox("", t["is_complete"], key=f"t_{t['id']}")
            c3.markdown(f"~~{t['content']}~~" if done else t["content"])
            if done != t["is_complete"]:
                supabase.table("tasks").update({"is_complete": done}).eq(
                    "id", t["id"]
                ).execute()
                st.rerun()

    # --- TAB 2: CALENDRIER ---
    with tab2:
        evts = [
            {
                "title": t["content"],
                "start": t["due_date"],
                "backgroundColor": "#808080" if t["is_complete"] else "#3788d8",
            }
            for t in tasks
            if t["due_date"]
        ]
        calendar(events=evts)

    # --- TAB 3: NOTES ---
    with tab3:
        col_list, col_edit = st.columns([1, 3])
        with col_list:
            if st.button("➕ Nouvelle Note"):
                st.session_state.note_active = None
            try:
                notes = (
                    supabase.table("notes")
                    .select("*")
                    .eq("user_email", st.session_state.user.email)
                    .order("created_at", desc=True)
                    .execute()
                    .data
                )
            except:
                notes = []
            for n in notes:
                if st.button(
                    f"📄 {n['title'] or 'Sans titre'}",
                    key=f"n_{n['id']}",
                    use_container_width=True,
                ):
                    st.session_state.note_active = n
        with col_edit:
            d_t = (
                st.session_state.note_active["title"]
                if st.session_state.note_active
                else ""
            )
            d_c = (
                st.session_state.note_active["content"]
                if st.session_state.note_active
                else ""
            )
            with st.form("n_form"):
                ti = st.text_input("Titre", value=d_t)
                co = st.text_area("Contenu", value=d_c, height=300)
                if st.form_submit_button("Sauvegarder"):
                    if st.session_state.note_active:
                        supabase.table("notes").update({"title": ti, "content": co}).eq(
                            "id", st.session_state.note_active["id"]
                        ).execute()
                    else:
                        supabase.table("notes").insert(
                            {
                                "user_email": st.session_state.user.email,
                                "title": ti,
                                "content": co,
                            }
                        ).execute()
                    st.rerun()

else:
    st.info("Connectez-vous pour voir votre Tableau de Bord.")
    e = st.text_input("Email")
    p = st.text_input("Mot de passe", type="password")
    if st.button("Connexion"):
        sign_in(e, p)
        st.rerun()
