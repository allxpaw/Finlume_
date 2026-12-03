import subprocess
import sys
from pathlib import Path


def started_by_streamlit():
    try:
        from streamlit.runtime import exists
        return bool(exists())
    except Exception:
        return True


if not started_by_streamlit():
    print("Finlume запускается через Streamlit...")
    try:
        subprocess.call([sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve())])
    except KeyboardInterrupt:
        pass
    raise SystemExit

import streamlit as st
import ai
import auth
import database
import logic
from logic import money

st.set_page_config(page_title="Finlume", page_icon=":material/savings:")
database.initialize()

if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "username" not in st.session_state:
    st.session_state.username = None

if st.session_state.user_id is None:
    st.title("Finlume")
    st.subheader("Личный финансовый кабинет")
    login_tab, register_tab = st.tabs(["Вход", "Регистрация"])

    with login_tab:
        with st.form("login_form"):
            login_name = st.text_input("Логин", key="login_name")
            login_password = st.text_input("Пароль", type="password", key="login_password")
            login_submit = st.form_submit_button("Войти", type="primary", use_container_width=True)
        if login_submit:
            try:
                user = auth.login(login_name, login_password)
                st.session_state.user_id = user["id"]
                st.session_state.username = user["username"]
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    with register_tab:
        st.caption("Логин: 3–32 латинских символа, цифры, точка, дефис или _. Пароль — от 8 символов.")
        with st.form("register_form"):
            new_name = st.text_input("Придумайте логин", key="register_name")
            new_password = st.text_input("Придумайте пароль", type="password", key="register_password")
            repeat_password = st.text_input("Повторите пароль", type="password", key="repeat_password")
            register_submit = st.form_submit_button("Создать аккаунт", type="primary", use_container_width=True)
        if register_submit:
            if new_password != repeat_password:
                st.error("Пароли не совпадают.")
            else:
                try:
                    user_id = auth.register(new_name, new_password)
                    user = database.get_user_by_id(user_id)
                    st.session_state.user_id = user_id
                    st.session_state.username = user["username"]
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
                except Exception:
                    st.error("Не удалось создать аккаунт. Проверьте доступ к файлу базы данных и повторите попытку.")
    st.stop()

# Проверяем, что аккаунт всё ещё существует; ID берётся только из серверной сессии.
current_user = database.get_user_by_id(st.session_state.user_id)
if current_user is None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()

user_id = current_user["id"]
data = logic.load(user_id)

with st.sidebar:
    st.write(f"Вы вошли как **{current_user['username']}**")
    if st.button("Выйти", use_container_width=True):
        # Удаляем все данные сессии, чтобы следующий пользователь не увидел прежний интерфейс.
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


def do(action, *args):
    try:
        action(data, *args)
        logic.save(data, user_id)
    except ValueError as error:
        st.error(str(error))
        return
    st.rerun()


st.title("Finlume") 
lvl, progress = logic.level(data)
st.caption(f"Уровень {lvl} · до следующего: {10 - progress} операций")

tab_home, tab_ops, tab_goals, tab_pay, tab_ai = st.tabs(["Главная", "Операции", "Цели", "Платежи", "ИИ"])

 
with tab_home:
    free = logic.free_money(data)
    st.metric("Баланс", money(logic.balance(data)))
    left, right = st.columns(2)
    left.metric("В целях", money(logic.saved_in_goals(data)))
    right.metric("Свободные деньги", money(free))
    if free < 0:
        st.warning("Свободных денег нет: баланс не покрывает цели и платежи этого месяца.")
    with st.expander("Стартовый баланс"):
        start = st.number_input("Сколько у вас сейчас, ₽", min_value=0.0, step=100.0,
                                value=data["start_balance"] / 100)
        if st.button("Сохранить стартовый баланс"):
            do(logic.set_start_balance, start)
    by_category = logic.expenses_by_category(data)
    if by_category:
        st.subheader("Расходы по категориям, ₽")
        st.bar_chart({name: kop / 100 for name, kop in by_category.items()}, color="#E5484D")

with tab_ops:
    with st.form("new_op", clear_on_submit=True):
        kind = st.radio("Тип", ["expense", "income"], horizontal=True,
                        format_func=lambda k: "Расход" if k == "expense" else "Доход")
        title = st.text_input("Название")
        amount = st.number_input("Сумма, ₽", min_value=0.0, step=50.0)
        category = st.selectbox("Категория", logic.CATEGORIES)
        if st.form_submit_button("Добавить", type="primary"):
            do(logic.add_operation, kind, title, amount, category)
    for op in reversed(data["operations"]):
        sign = "+" if op["kind"] == "income" else "−"
        col_text, col_button = st.columns([5, 1])
        col_text.write(f"{op['date']} · {op['title']} ({op['category']}): **{sign}{money(op['amount'])}**")
        if col_button.button("Удалить", key=f"del_op_{op['id']}"):
            do(logic.delete_operation, op["id"])
    if not data["operations"]:
        st.info("Операций пока нет. Добавьте первую.")


with tab_goals:
    with st.form("new_goal", clear_on_submit=True):
        goal_title = st.text_input("Название цели")
        goal_amount = st.number_input("Сколько нужно накопить, ₽", min_value=0.0, step=1000.0)
        if st.form_submit_button("Создать цель"):
            do(logic.add_goal, goal_title, goal_amount)
    for goal in data["goals"]:
        st.subheader(goal["title"])
        st.progress(min(1.0, goal["saved"] / goal["target"]))
        st.write(f"Накоплено {money(goal['saved'])} из {money(goal['target'])}")
        put = st.number_input("Отложить, ₽", min_value=0.0, step=100.0, key=f"put_{goal['id']}")
        if st.button("Отложить в цель", key=f"goal_{goal['id']}"):
            do(logic.add_to_goal, goal["id"], put)
    if not data["goals"]:
        st.info("Целей пока нет.")


with tab_pay:
    with st.form("new_payment", clear_on_submit=True):
        pay_title = st.text_input("Название платежа (каждый месяц)")
        pay_amount = st.number_input("Сумма, ₽", min_value=0.0, step=50.0, key="pay_amount")
        if st.form_submit_button("Добавить платёж"):
            do(logic.add_payment, pay_title, pay_amount)
    unpaid_ids = [p["id"] for p in logic.unpaid_payments(data)]
    for payment in data["payments"]:
        col_text, col_button = st.columns([4, 1])
        paid = payment["id"] not in unpaid_ids
        col_text.write(f"{payment['title']}: **{money(payment['amount'])}**" + (" · оплачено в этом месяце" if paid else ""))
        if not paid and col_button.button("Оплатить", key=f"pay_{payment['id']}"):
            do(logic.pay_payment, payment["id"])
    if not data["payments"]:
        st.info("Платежей пока нет.")


with tab_ai:
    if not ai.configured():
        st.info("Добавьте ключ в файл .env (строка GIGACHAT_CREDENTIALS=...), см. README. Без ключа остальной сайт работает.")
    question = st.text_area("Вопрос по вашим финансам", placeholder="Хватит ли мне денег до конца месяца?")
    if st.button("Спросить", type="primary"):
        try:
            with st.spinner("Думаю..."):
                st.write(ai.ask(question, data))
        except (ai.AIError, ValueError) as error:
            st.error(str(error))
    st.caption("ИИ получает только итоговые цифры (баланс, цели, платежи, расходы по категориям), без ключа и без названий ваших операций.")
 