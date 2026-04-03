import requests
import pandas as pd
import time
import random
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.wildberries.ru/",
    "Origin": "https://www.wildberries.ru",
    "Connection": "keep-alive",
}

DEST = "-1257786"
REGIONS = "80,64,38,4,115,83,33,68,70,69,30,86,75,40,1,66,48,110,31,22,71,114"
COUPONS_GEO = "12,3,18,15,21"

PAGE_DELAY = 2.0
RANDOM_DELAY = (0.5, 1.0)
MAX_WORKERS = 10



def search_products(query: str, page: int = 1) -> Dict[str, Any] | None:
    url = "https://search.wb.ru/exactmatch/ru/common/v4/search"
    params = {
        "query": query,
        "page": page,
        "resultset": "catalog",
        "appType": 1,
        "curr": "rub",
        "lang": "ru",
        "dest": DEST,
        "sort": "popular",
        "spp": 0,
    }
    try:
        time.sleep(random.uniform(*RANDOM_DELAY))
        response = requests.get(url, headers=HEADERS, params=params)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        time_sleep = 10
        while e.response.status_code == 429:
            print(f"\rСлишком много запросов (429). Ждём {time_sleep} секунд...", end="")
            time.sleep(time_sleep)
            try:
                response = requests.get(url, headers=HEADERS, params=params)
                response.raise_for_status()
                return response.json()
            except Exception as retry_e:
                if time_sleep > 30: #Можно увеличить для большего количества обработаных заявок
                    return None
                e = retry_e
                time_sleep += 5
        else:
            return None

def get_all_products(query: str) -> List[Dict[str, Any]]:
    all_products = []
    page = 1
    while True:
        data = search_products(query, page)
        if "products" in data:
            products = data["products"]
        elif "data" in data:
            products = data["data"]
        else:
            products = []
        if products == "" or products == [] or type(products) == str:
            continue
        all_products.extend(products)
        if len(all_products) > 1000: #Можно увеличить или убрать для увеличения количества обработанных заявок
            break
        print(f"\rСобрано {len(all_products)} товаров (страница {page})", end='')
        page += 1
        time.sleep(PAGE_DELAY)
    return all_products

#           Важно: У меня не вышло обойти защиту WB для информации с карточки, я пробовал три разных эндпоинта.

def get_card_detail(nm: int) -> Dict[str, Any] | None:
    url = "https://card.wb.ru/cards/detail"
    params = {
        "spp": 0,
        "regions": REGIONS,
        "pricemarginCoeff": 1.0,
        "reg": 0,
        "appType": 1,
        "emp": 0,
        "locale": "ru",
        "lang": "ru",
        "curr": "rub",
        "couponsGeo": COUPONS_GEO,
        "dest": DEST,
        "nm": nm,
    }
    # "https://card.wb.ru/cards/v2/detail"
    # "https://wbx-content-v2.wb.ru/wbxs-content/v2/cards/published"
    # "https://catalog.wb.ru/catalog/detail/v4"
    try:
        time.sleep(random.uniform(*RANDOM_DELAY))
        response = requests.get(url, headers=HEADERS, params=params) #Выдает 404, возможно ВБ закрыли эти эндпоинты
        if response.status_code == 200:
            data = response.json()
            if "data" in data and "products" in data["data"] and data["data"]["products"]:
                return data["data"]["products"][0]
        return None
    except Exception:
        return None

def extract_photos(card_data: Dict) -> str:
    if not card_data:
        return ""
    pics = card_data.get("pics", 0)
    nm = card_data.get("id")
    if nm and pics:
        vol = nm // 100000
        part = nm // 1000
        urls = [f"https://basket-{i%10}.wb.ru/vol{vol}/part{part}/{nm}/images/c{i}/1.jpg" for i in range(1, pics+1)]
        return ", ".join(urls)
    return ""

def extract_characteristics(card_data: Dict) -> str:
    if not card_data:
        return ""
    options = card_data.get("options", [])
    return "; ".join([f"{o.get('name','')}: {o.get('value','')}" for o in options if o.get('name') and o.get('value')])

def extract_sizes_and_stocks(card_data: Dict) -> tuple:
    if not card_data:
        return "", 0
    sizes = card_data.get("sizes", [])
    size_names = set()
    total_stock = 0
    for s in sizes:
        if s.get("name"):
            size_names.add(s["name"])
        for stock in s.get("stocks", []):
            total_stock += stock.get("qty", 0)
    return ", ".join(sorted(size_names)), total_stock

def extract_seller_info(card_data: Dict) -> tuple:
    if not card_data:
        return "", ""
    name = card_data.get("supplier", "")
    sid = card_data.get("supplierId")
    url = f"https://www.wildberries.ru/seller/{sid}" if sid else ""
    return name, url

def process_product(prod: Dict) -> Dict:
    if type(prod) == str:
        return {}
    nm = prod.get("id")
    card = get_card_detail(nm) # Скорее всего выдаст None
    if not card:
        card = prod
    return {
        "Ссылка на товар": f"https://www.wildberries.ru/catalog/{nm}/detail.aspx",
        "Артикул": nm,
        "Название": prod.get("name", ""),
        "Цена": prod.get("salePriceU", 0) / 100,
        "Описание": card.get("description", ""),
        "Ссылки на изображения": extract_photos(card),
        "Характеристики": extract_characteristics(card),
        "Название продавца": extract_seller_info(card)[0],
        "Ссылка на продавца": extract_seller_info(card)[1],
        "Размеры товара": extract_sizes_and_stocks(card)[0],
        "Остатки по товару": extract_sizes_and_stocks(card)[1],
        "Рейтинг": prod.get("rating", 0),
        "Количество отзывов": prod.get("feedbacks", 0),
    }

def collect_catalog(query: str) -> List[Dict]:
    print("Поиск товаров")
    products = get_all_products(query)
    print(f"\nНайдено товаров: {len(products)}")
    catalog = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(process_product, p) for p in products]
        for i, future in enumerate(futures, 1):
            item = future.result()
            if item:
                catalog.append(item)
            print(f"\rОбработано {i}/{len(products)}", end='')
    print()
    return catalog

def save_excel(data: List[Dict], filename: str):
    df = pd.DataFrame(data)
    df.to_excel(filename, index=False, engine="openpyxl")
    print(f"Сохранён {filename}")

def filter_catalog(data: List[Dict]) -> List[Dict]:
    filtered = []
    for item in data:
        if item["Рейтинг"] >= 4.5 and item["Цена"] <= 10000:
            chars = item["Характеристики"]
            if chars and "Россия" in chars:
                filtered.append(item)
    print(f"Отфильтровано {len(filtered)} из {len(data)}")
    return filtered # Будет пустым т.к. нет детальных данных

def main():
    query = "пальто из натуральной шерсти"
    full_catalog = collect_catalog(query)
    save_excel(full_catalog, "full_catalog.xlsx")
    filtered_catalog = filter_catalog(full_catalog)
    save_excel(filtered_catalog, "filtered_catalog.xlsx")


if __name__ == "__main__":
    main()
