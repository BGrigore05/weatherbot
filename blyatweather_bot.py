import os
import asyncio
import logging
import requests
from datetime import datetime, timezone
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from aiohttp import web  # Для создания микро-сервера под Render

# Получаем токены из переменных окружения (для безопасности)
TELEGRAM_TOKEN = os.getenv("8853691362:AAGyixy8bC3sPEb3GZHIMlSWP8mNOuWroPE")
WEATHER_API_KEY = os.getenv("32ff52b45d62d27ca576825372323733")

DEFAULT_CITY = "Rîșcani"

# Инициализируем бота и диспетчер
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()

logging.basicConfig(level=logging.INFO)

# --- Блок функций погоды (остался прежним) ---

def get_current_weather(city_name=None, lat=None, lon=None):
    if lat and lon:
        url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={WEATHER_API_KEY}&units=metric&lang=ru"
    else:
        url = f"https://api.openweathermap.org/data/2.5/weather?q={city_name}&appid={WEATHER_API_KEY}&units=metric&lang=ru"
    response = requests.get(url)
    return response.json() if response.status_code == 200 else None

def get_weather_forecast(city_name=None, lat=None, lon=None):
    if lat and lon:
        url = f"https://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&appid={WEATHER_API_KEY}&units=metric&lang=ru"
    else:
        url = f"https://api.openweathermap.org/data/2.5/forecast?q={city_name}&appid={WEATHER_API_KEY}&units=metric&lang=ru"
    response = requests.get(url)
    return response.json() if response.status_code == 200 else None

def analyze_precipitation(forecast_data):
    if not forecast_data:
        return "Не удалось загрузить прогноз осадков."
        
    timezone_offset = forecast_data["city"]["timezone"]
    rain_times = []
    thunderstorm_times = []
    
    for item in forecast_data["list"][:8]:
        local_dt = datetime.fromtimestamp(item["dt"] + timezone_offset, tz=timezone.utc)
        time_str = local_dt.strftime("%H:%M")
        
        for weather in item["weather"]:
            weather_id = weather["id"]
            if 200 <= weather_id <= 232:
                thunderstorm_times.append(time_str)
            elif 300 <= weather_id <= 321 or 500 <= weather_id <= 531:
                rain_times.append(time_str)

    report = "☔ **Прогноз осадков на ближайшие 24 часа:**\n"
    if rain_times:
        if len(rain_times) == 1:
            report += f"• 🌧️ **Дождь:** Ожидается небольшой дождь около {rain_times[0]}\n"
        else:
            report += f"• 🌧️ **Дождь:** Да, прогнозируется с ~{rain_times[0]} до ~{rain_times[-1]}\n"
    else:
        report += "• ☀️ **Дождь:** Сегодня без осадков, зонт не нужен!\n"
        
    if thunderstorm_times:
        report += f"• ⚡ **Гроза:** Ожидается гроза в районе: {', '.join(thunderstorm_times)}! Будь осторожен ⛈️\n"
    else:
        report += "• 🛡️ **Гроза:** Грозы не намечается\n"
        
    return report

def format_weather_message(current_data, forecast_data):
    city = current_data["name"]
    temp = round(current_data["main"]["temp"])
    feels_like = round(current_data["main"]["feels_like"])
    humidity = current_data["main"]["humidity"]
    wind_speed = current_data["wind"]["speed"]
    description = current_data["weather"][0]["description"].capitalize()
    
    emoji_map = {
        "ясно": "☀️", "облачно": "☁️", "пасмурно": "☁️", 
        "дождь": "🌧️", "ливень": "🌧️", "гроза": "⛈️", 
        "снег": "❄️", "туман": "🌫️"
    }
    
    emoji = "🌡️"
    for key, val in emoji_map.items():
        if key in description.lower():
            emoji = val
            break

    message = (
        f"📍 **Погода в: {city}**\n"
        f"{emoji} {description}\n\n"
        f"🌡️ Температура: {temp}°C (ощущается как {feels_like}°C)\n"
        f"💨 Ветер: {wind_speed} м/с\n"
        f"💧 Влажность: {humidity}%\n\n"
        f"-----------------------------\n"
    )
    message += analyze_precipitation(forecast_data)
    return message

def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Узнать погоду дома")],
            [KeyboardButton(text="📍 Отправить геопозицию", request_location=True)]
        ],
        resize_keyboard=True
    )
    return keyboard

@dp.message(Command("start"))
async def send_welcome(message: types.Message):
    await message.answer(
        "Привет! Я твой продвинутый погодный ассистент. Я не просто показываю температуру, "
        "но и анализирую вероятность дождей и гроз на сутки вперед! Попробуй 👇",
        reply_markup=get_main_keyboard()
    )

@dp.message(F.text)
async def handle_message(message: types.Message):
    city = DEFAULT_CITY if message.text == "Узнать погоду дома" else message.text
    current_data = get_current_weather(city_name=city)
    forecast_data = get_weather_forecast(city_name=city)
    
    if current_data and forecast_data:
        await message.answer(format_weather_message(current_data, forecast_data), parse_mode="Markdown")
    else:
        await message.answer("Не удалось найти такой город. Проверь название.")

@dp.message(F.location)
async def handle_location(message: types.Message):
    lat = message.location.latitude
    lon = message.location.longitude
    current_data = get_current_weather(lat=lat, lon=lon)
    forecast_data = get_weather_forecast(lat=lat, lon=lon)
    
    if current_data and forecast_data:
        await message.answer(format_weather_message(current_data, forecast_data), parse_mode="Markdown")
    else:
        await message.answer("Не удалось получить погоду по этим координатам.")

# --- Микро-веб-сервер для удержания процесса на Render ---
async def handle_web_request(request):
    return web.Response(text="Bot is running!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_web_request)
    runner = web.AppRunner(app)
    await runner.setup()
    
    # Render автоматически передает порт в переменную PORT
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Web server started on port {port}")

# Запуск бота и веб-сервера параллельно
async def main():
    await start_web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())