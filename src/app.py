"""Страница Streamlit. Запуск: streamlit run src/app.py"""
import streamlit as st

from config import load_config

cfg = load_config()

st.set_page_config(page_title="Ashyq Aspan", page_icon="🌫️")
st.title("Ashyq Aspan — можно ли завтра урок на улице?")
st.info("Прототип в разработке. Прогноз — рекомендация для школы, "
        "не медицинское и не официальное решение.")

point = st.selectbox("Точка", [p["name"] for p in cfg["points"]])
day = st.radio("День", ["Завтра", "Послезавтра"], horizontal=True)
shift = st.radio("Смена", ["Первая (08:00–13:00)", "Вторая (13:00–18:00)"], horizontal=True)

st.caption("Данные: Open-Meteo, CAMS (Copernicus), OpenAQ.")
