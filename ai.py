
import os
import time
import uuid
from pathlib import Path

import requests

import logic
from logic import money

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
API_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
SYSTEM = ("Ты помощник по личным финансам в приложении MONEY QUEST. Отвечай по-русски, коротко и по делу. "
          "Используй только цифры из блока ДАННЫЕ, ничего не выдумывай. Не давай инвестиционных советов.")
token = {"value": "", "until": 0}


class AIError(Exception):
    pass
def read_env_file():
    
    path = Path(__file__).parent / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip('"'))


def key():
    read_env_file()
    return os.environ.get("GIGACHAT_CREDENTIALS", "").strip()


def configured():
    return bool(key())


def post(url, **kwargs):
    verify = os.environ.get("GIGACHAT_CA_BUNDLE") or os.environ.get("GIGACHAT_VERIFY_SSL", "true").lower() != "false"
    try:
        answer = requests.post(url, timeout=30, verify=verify, **kwargs)
    except requests.exceptions.SSLError:
        raise AIError("Не прошла проверка сертификата Сбера. Добавьте в .env строку GIGACHAT_VERIFY_SSL=false "
                      "(только для личного компьютера) или укажите GIGACHAT_CA_BUNDLE.")
    except requests.exceptions.Timeout:
        raise AIError("GigaChat не ответил вовремя. Попробуйте ещё раз.")
    except requests.exceptions.RequestException:
        raise AIError("Нет связи с GigaChat. Проверьте интернет.")
    if answer.status_code in (401, 403):
        token["value"] = ""
        raise AIError("Неверный ключ GigaChat. Проверьте GIGACHAT_CREDENTIALS в файле .env.")
    if answer.status_code == 429:
        raise AIError("Слишком много запросов. Подождите немного.")
    if answer.status_code != 200:
        raise AIError(f"GigaChat вернул ошибку (код {answer.status_code}).")
    return answer.json()


def get_token():
    if token["value"] and token["until"] > time.time() + 60:
        return token["value"]
    if not configured():
        raise AIError("Ключ GigaChat не задан. Добавьте GIGACHAT_CREDENTIALS в файл .env.")
    reply = post(OAUTH_URL, data={"scope": os.environ.get("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")},
                 headers={"Authorization": f"Basic {key()}", "RqUID": str(uuid.uuid4()),
                          "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    token["value"] = reply.get("access_token", "")
    token["until"] = reply.get("expires_at", 0) / 1000 or time.time() + 1500
    return token["value"]


def facts(data):
    """Текст «ДАННЫЕ»: только цифры, посчитанные программой. Ключа и личных данных тут нет."""
    lines = [f"Баланс: {money(logic.balance(data))}",
             f"Свободные деньги: {money(logic.free_money(data))}",
             f"В целях накоплено: {money(logic.saved_in_goals(data))}"]
    lines += [f"Цель «{g['title']}»: {money(g['saved'])} из {money(g['target'])}" for g in data["goals"]]
    lines += [f"Неоплаченный платёж «{p['title']}»: {money(p['amount'])}" for p in logic.unpaid_payments(data)]
    lines += [f"Расходы, {name}: {money(kop)}" for name, kop in logic.expenses_by_category(data).items()]
    return "\n".join(lines)


def ask(question, data):
    question = question.strip()
    if not question:
        raise ValueError("Напишите вопрос.")
    reply = post(API_URL, headers={"Authorization": f"Bearer {get_token()}", "Content-Type": "application/json"},
                 json={"model": os.environ.get("GIGACHAT_MODEL", "GigaChat"), "temperature": 0.2, "max_tokens": 600,
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": f"ДАННЫЕ:\n{facts(data)}\n\nВОПРОС: {question[:500]}"}]})
    try:
        return reply["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, AttributeError):
        raise AIError("GigaChat ответил в непонятном формате.")
