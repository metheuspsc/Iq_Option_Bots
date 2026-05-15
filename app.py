import os
import threading
import time

import streamlit as st
from dotenv import load_dotenv

from bots.rf_bot import RandomForestBot
from exchanges.iq_option_exchange import IQOptionExchange

load_dotenv()

LOG_LIMIT = 200
REFRESH_SECONDS = 1.5


def image_and_header():
    col1, _, col2 = st.columns([30, 10, 40])
    with col1:
        st.image("static/personagem2.png", use_column_width=True)
    with col2:
        st.write("# World's most amazing trading bots!!!")


def login_form():
    with st.sidebar.form("Login"):
        username = st.text_input("Username", value=os.getenv("IQ_USERNAME", ""))
        password = st.text_input(
            "Password", type="password", value=os.getenv("IQ_PASSWORD", "")
        )
        account_type = st.selectbox("Balance type", ["PRACTICE", "REAL"])
        exchange_name = st.selectbox("Exchange", ["IQ Option"])

        if not st.form_submit_button("Login"):
            return

        if account_type == "REAL":
            st.sidebar.warning("Modo REAL seleccionado. Estás operando con dinero real.")

        if exchange_name != "IQ Option":
            raise NoExchangeException()

        try:
            exchange = IQOptionExchange(
                username=username,
                password=password,
                account_type=account_type,
            )
            _ = exchange.api  # forces connect; raises on failure
        except ConnectionError as e:
            st.sidebar.error(str(e))
            return

        st.session_state.exchange = exchange
        st.session_state.logged = True
        st.rerun()


def bot_controls():
    st.session_state.pair = st.sidebar.selectbox("Asset to trade", ["EURUSD"])
    st.session_state.bot_type = st.sidebar.selectbox("Bot Type", ["Random Forests"])
    st.session_state.entry_value = st.sidebar.number_input("Entry value", min_value=1, value=10)
    st.session_state.stop_gain = st.sidebar.number_input("Stop gain", min_value=1, value=100)
    st.session_state.stop_loss = st.sidebar.number_input("Stop loss", min_value=1, value=100)

    col1, col2 = st.sidebar.columns(2)
    bot = st.session_state.get("bot")
    running = bot is not None and not bot.is_stopped()

    if col1.button("Run Bot!", disabled=running):
        start_bot()
        st.rerun()

    if col2.button("Stop Bot", disabled=not running):
        bot.stop()
        st.rerun()

    if st.sidebar.button("Logout"):
        if running:
            bot.stop()
        st.session_state.clear()
        st.rerun()


def start_bot():
    if st.session_state.bot_type == "Random Forests":
        bot = RandomForestBot(
            exchange=st.session_state.exchange,
            entry_value=st.session_state.entry_value,
            stop_gain=st.session_state.stop_gain,
            stop_loss=st.session_state.stop_loss,
            pair=st.session_state.pair,
        )
    else:
        raise NoBotException()

    thread = threading.Thread(target=bot.run, daemon=True)
    thread.start()

    st.session_state.bot = bot
    st.session_state.bot_thread = thread
    st.session_state.bot_logs = []


def render_bot_state():
    bot = st.session_state.get("bot")
    if bot is None:
        st.info("Configura la estrategia y pulsa **Run Bot!** en la barra lateral.")
        return

    for level, msg in bot.drain_messages():
        st.session_state.bot_logs.append((level, msg))
    st.session_state.bot_logs = st.session_state.bot_logs[-LOG_LIMIT:]

    status_col, profit_col = st.columns(2)
    status_col.metric("Estado", "Detenido" if bot.is_stopped() else "Corriendo")
    profit_col.metric("Lucro Líquido", f"{round(bot.lucro, 2)}")

    if bot._chart_df is not None:
        st.line_chart(bot._chart_df["close"])

    st.subheader("Log")
    for level, msg in reversed(st.session_state.bot_logs[-30:]):
        renderer = {"info": st.info, "warning": st.warning, "error": st.error}.get(level, st.info)
        renderer(msg)

    if not bot.is_stopped():
        time.sleep(REFRESH_SECONDS)
        st.rerun()


def core():
    image_and_header()

    if not st.session_state.get("logged"):
        login_form()
        return

    bot_controls()
    render_bot_state()


class NoExchangeException(Exception):
    pass


class NoBotException(Exception):
    pass


if __name__ == "__main__":
    core()
