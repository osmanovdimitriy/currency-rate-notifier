import requests
from bs4 import BeautifulSoup

def get_usd_rub():
    url = "https://www.cbr.ru/currency_base/daily/"
    resp = requests.get(url)
    soup = BeautifulSoup(resp.text, 'html.parser')
    # На странице есть таблица с классом "data", ищем строку с USD
    table = soup.find('table', class_='data')
    rows = table.find_all('tr')
    for row in rows:
        cols = row.find_all('td')
        if len(cols) >= 5 and cols[1].text.strip() == "USD":
            # курс в четвёртой колонке (индекс 4), заменяем запятую на точку
            rate_str = cols[4].text.replace(',', '.')
            return float(rate_str)
    return None
if __name__ == "__main__":
    rate = get_usd_rub()
    print(f"Курс USD: {rate}")