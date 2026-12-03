"""данные и расчёты мама"""

import database
from datetime import date #для работы с временем
from decimal import Decimal, InvalidOperation #десятичные числа 

CATEGORIES = ["Продукты", "Транспорт", "Жильё", "Развлечения", "Здоровье", "Другое"]
# создаю переменную  которое равноо окружению  с названием + превращяю в сстроку и указываю путь  
# список 

def load(user_id):
    """Загрузить только личный проект авторизованного пользователя."""
    return database.load_project(user_id)


def save(data, user_id):
    """Сохранить изменения только в проект текущего пользователя."""
    database.save_project(user_id, data)


def to_kop(rubles): # Превращает рубли в копейки. Умножает на 100, округляет
    try:
        kop = int((Decimal(str(rubles)) * 100).quantize(Decimal("1")))
    except InvalidOperation:
        raise ValueError("Введите сумму числом.")
    if kop <= 0:
        raise ValueError("Сумма должна быть больше нуля.")
    return kop


def money(kop): #из 85050 делает красивое 850,50 ₽, с пробелом между тысячами
    rubles, rest = divmod(abs(kop), 100)#деление с остатком
    text = f"{rubles:,}".replace(",", " ") + (f",{rest:02d}" if rest else "")
    return ("-" if kop < 0 else "") + text + " ₽"


def check_title(title): #убирает пробелы по краям и не даёт оставить название пустым
    title = title.strip()
    if not title:
        raise ValueError("Введите название.")
    return title[:100]


def next_id(items): #выдаёт новый номер записи 
    return max([item["id"] for item in items], default=0) + 1



def balance(data): #Начинает со стартового баланса, потом идёт по всем операциям
    total = data["start_balance"]
    for op in data["operations"]:
        total += op["amount"] if op["kind"] == "income" else -op["amount"]
    return total


def saved_in_goals(data):  #сумма денег 
    return sum(goal["saved"] for goal in data["goals"])


def this_month(): #текущий месяц
    return date.today().strftime("%Y-%m") 


def unpaid_payments(data):  #платежи, которые в этом месяце  не оплачены
    return [p for p in data["payments"] if p["paid_month"] != this_month()]


def free_money(data): #свободные деньги = баланс − деньги в целях − неоплаченные платежи этого месяца
    """Баланс минус деньги в целях минус неоплаченные платежи этого месяца."""
    return balance(data) - saved_in_goals(data) - sum(p["amount"] for p in unpaid_payments(data))


def expenses_by_category(data): # складывает расходы по категориям для графика
    result = {}
    for op in data["operations"]:
        if op["kind"] == "expense":
            result[op["category"]] = result.get(op["category"], 0) + op["amount"]
    return result


def level(data): # считает лвл
    """Каждые 10 записанных операций — новый уровень."""
    count = len(data["operations"])
    return 1 + count // 10, count % 10



def set_start_balance(data, rubles):
    data["start_balance"] = to_kop(rubles) if rubles else 0


def add_operation(data, kind, title, rubles, category): #проверяет название и сумму, добавляет запись с сегодняшней датой
    data["operations"].append({
        "id": next_id(data["operations"]), "kind": kind, "title": check_title(title),
        "amount": to_kop(rubles), "category": category, "date": date.today().isoformat(),
    })


def delete_operation(data, op_id): #оставляет все записи, кроме той, что удаляем
    data["operations"] = [op for op in data["operations"] if op["id"] != op_id]


def add_goal(data, title, rubles): #создаёт цель с нулём накоплено
    data["goals"].append({"id": next_id(data["goals"]), "title": check_title(title),
                          "target": to_kop(rubles), "saved": 0})


def add_to_goal(data, goal_id, rubles): #откладывает деньги в цель
    kop = to_kop(rubles)
    if kop > balance(data) - saved_in_goals(data):
        raise ValueError("Нельзя отложить больше, чем есть на балансе вне целей.")
    for goal in data["goals"]:
        if goal["id"] == goal_id:
            goal["saved"] += kop


def add_payment(data, title, rubles): #добавляет ежемесячный платёж.
    data["payments"].append({"id": next_id(data["payments"]), "title": check_title(title),
                             "amount": to_kop(rubles), "paid_month": ""})


def pay_payment(data, payment_id): #оплата: создаёт обычный расход и отмечает платёж оплаченным на этот месяц
    """Оплата: появляется обычный расход, а платёж до конца месяца считается оплаченным."""
    for payment in data["payments"]:
        if payment["id"] == payment_id and payment["paid_month"] != this_month():
            add_operation(data, "expense", payment["title"], Decimal(payment["amount"]) / 100, "Жильё")
            payment["paid_month"] = this_month()
