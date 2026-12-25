"""Скачивает историю цен Росстата для продуктов из data/prices.json (ТЗ 3.3, этап 14).

Сайт Росстата с нашего компьютера не открывается, поэтому берём ту же выгрузку
(«Еженедельные средние потребительские цены», в среднем по России) с 1000bankov.ru:
на странице каждого продукта лежат данные графика — цена на каждую неделю с 2022 года.

Запуск из корня проекта:  python scripts/load_price_history.py
Результат — data/price_history.json. Сайт читает его при запуске, интернет ему не нужен.

Скрипт проверяет, что последняя цена на сайте совпадает с ценой в data/prices.json.
Не совпала — продукт не записывается, а в конце печатается, что не так.
"""

import html
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRICES_FILE = ROOT / "data" / "prices.json"
HISTORY_FILE = ROOT / "data" / "price_history.json"
PAGE = "https://1000bankov.ru/inflation/products/{}/"
PAUSE_SECONDS = 1  # не торопимся: одна страница в секунду

# Наш продукт -> страница на сайте. Несколько вариантов — берём тот, где совпадает цена.
SLUGS = {
    "яйца": ["yajca"],
    "молоко": ["moloko-pasterizovannoe", "moloko-pitevoe-celnoe-ultrapasterizovannoe-2-5-3-2-zhirnosti"],
    "соль": ["sol-povarennaya-pischevaya"],
    "творог": ["tvorog"],
    "мука пшеничная": ["muka-pshenichnaya"],
    "сахар": ["sahar"],
    "масло растительное": ["maslo-podsolnechnoe"],
    "картофель": ["kartofel"],
    "морковь": ["morkov"],
    "лук репчатый": ["luk"],
    "говядина": ["govyadina"],
    "свёкла": ["svekla-stolovaya"],
    "капуста белокочанная": ["kapusta-belokochannaya-svezhaya"],
    "вермишель": ["vermishel"],
    "бананы": ["banany"],
    "крупа гречневая": ["krupa-grechnevaya-yadrica"],
    "рис": ["ris-shlifovannyj"],
    "макароны": ["makaronnye-izdeliya-iz-pshenichnoj-muki-vysshego-sorta"],
    "помидоры": ["pomidory"],
    "сыр твёрдый": ["syry-tverdye-polutverdye-i-myagkie"],
    "масло сливочное": ["maslo-slivochnoe"],
    "хлеб белый": ["hleb-i-bulochnye-izdeliya-iz-pshenichnoj-muki-razlichnyh-sortov"],
    "огурцы": ["ogurcy"],
    "яблоки": ["yabloki"],
    "пшено": ["psheno"],
    "свинина": ["svinina"],
    "сметана": ["smetana"],
}
# Росстат даёт цену яиц за 10 штук, а у нас — за штуку
FACTORS = {"яйца": 0.1}
CHART = re.compile(r'data-chart-config="(\{&quot;labels&quot;.*?)"', re.S)


def download(slug):
    request = urllib.request.Request(PAGE.format(slug), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def weekly_prices(page):
    """Первый график на странице — цена по неделям: [(дата, цена)]."""
    match = CHART.search(page)
    if match is None:
        return None
    chart = json.loads(html.unescape(match.group(1)))
    values = chart["datasets"][0]["data"]
    return [
        (datetime.strptime(label, "%d.%m.%Y").date(), value)
        for label, value in zip(chart["labels"], values)
        if value is not None
    ]


def load_product(product, current):
    """История продукта или текст ошибки."""
    factor = FACTORS.get(product, 1)
    problems = []
    for slug in SLUGS[product]:
        time.sleep(PAUSE_SECONDS)
        try:
            points = weekly_prices(download(slug))
        except OSError as error:
            problems.append(f"{slug}: не скачалась ({error})")
            continue
        if not points:
            problems.append(f"{slug}: на странице нет графика")
            continue
        points = [(day, round(value * factor, 3)) for day, value in points]
        last_day, last_price = points[-1]
        if last_day.isoformat() != current["price_date"] or abs(last_price - current["price"]) > 0.01:
            problems.append(
                f"{slug}: последняя цена {last_price} на {last_day}, "
                f"а в prices.json {current['price']} на {current['price_date']}"
            )
            continue
        return {"slug": slug, "unit": current["unit"], "prices": [[d.isoformat(), v] for d, v in points]}
    return "; ".join(problems)


def main():
    current = {
        price["product"]: price
        for price in json.loads(PRICES_FILE.read_text(encoding="utf-8"))
        if price["source"] == "Росстат"
    }
    missing = sorted(set(current) - set(SLUGS))
    if missing:
        sys.exit(f"Нет страницы на сайте для: {', '.join(missing)}. Добавьте их в SLUGS.")

    products, errors = {}, {}
    for product in sorted(current):
        result = load_product(product, current[product])
        if isinstance(result, str):
            errors[product] = result
            print(f"✗ {product}: {result}")
        else:
            products[product] = result
            print(f"✓ {product}: {len(result['prices'])} недель, с {result['prices'][0][0]}")

    if errors:
        sys.exit(f"\nНе загружено {len(errors)} из {len(current)}. Файл не перезаписан.")
    history = {
        "source": "Росстат, еженедельные средние потребительские цены по России; "
                  "выгрузка с 1000bankov.ru/inflation/products/",
        "loaded_on": date.today().isoformat(),
        "products": products,
    }
    with HISTORY_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("{\n")
        file.write(f'  "source": {json.dumps(history["source"], ensure_ascii=False)},\n')
        file.write(f'  "loaded_on": "{history["loaded_on"]}",\n')
        file.write('  "products": {\n')
        # Одна строка на продукт: файл короткий, а изменения в git видно по продуктам
        lines = [
            f'    {json.dumps(name, ensure_ascii=False)}: {json.dumps(data, ensure_ascii=False)}'
            for name, data in products.items()
        ]
        file.write(",\n".join(lines))
        file.write("\n  }\n}\n")
    print(f"\nГотово: {len(products)} продуктов -> {HISTORY_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
