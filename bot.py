import logging
import json
import os
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

# ==================== НАСТРОЙКИ ====================
TOKEN = "8365713553:AAGLiHRhONjx1DXpL0VQxl_uBoV_qPICxAw"  # ЗАМЕНИ НА СВОЙ ТОКЕН!
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "dolphin-llama3:8b"

DATA_FILE = "users_data.json"

# ==================== ХРАНЕНИЕ ДАННЫХ ====================
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# Машина состояний
user_states = {}
# user_states[user_id] = {"state": "waiting_name", "temp_data": {}}

# ==================== КЛАВИАТУРЫ ====================
def get_main_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🎭 Создать персонажа"), KeyboardButton("📝 Мой персонаж")],
        [KeyboardButton("💬 Общаться"), KeyboardButton("❓ Помощь")]
    ], resize_keyboard=True)

def get_generation_choice_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🤖 Сгенерировать нейросетью", callback_data="generate_first")],
        [InlineKeyboardButton("✍️ Написать самому", callback_data="write_manually")]
    ])

# ==================== ГЕНЕРАЦИЯ ЧЕРЕЗ OLLAMA ====================
async def generate_via_ollama(prompt, max_tokens=150):
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json={
                "model": MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"num_predict": max_tokens}
            }) as response:
                if response.status == 200:
                    result = await response.json()
                    return result.get("response", "🤖 Нейросеть не дала ответа.").strip()
                else:
                    return f"❌ Ошибка Ollama (код {response.status})"
    except Exception as e:
        return f"⚠️ Не удалось подключиться к Ollama. Убедись, что она запущена.\nОшибка: {e}"

# ==================== КОМАНДЫ ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *Добро пожаловать в Character Forge!*\n\n"
        "Здесь ты можешь создать своего персонажа и общаться с ним через нейросеть.\n"
        "Используй кнопки ниже или команды:\n"
        "/create - создать персонажа\n"
        "/character - информация о персонаже\n"
        "/chat - начать общение",
        reply_markup=get_main_keyboard(),
        parse_mode="Markdown"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🆘 *Помощь*\n\n"
        "• *Создать персонажа* - придумай имя и описание, затем выбери способ создания первой реплики\n"
        "• *Мой персонаж* - просмотр текущего персонажа\n"
        "• *Общаться* - чат с твоим персонажем\n"
        "• Под каждым сообщением есть кнопка \"🔄 Перегенерировать\"\n\n"
        "Персонаж запоминает контекст диалога!",
        parse_mode="Markdown"
    )

# ==================== СОЗДАНИЕ ПЕРСОНАЖА (кнопочная версия) ====================
async def create_character(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_states[user_id] = {
        "state": "waiting_name",
        "temp_data": {}
    }
    await update.message.reply_text(
        "🎭 *Создание персонажа*\n\nШаг 1/3: Придумай имя для персонажа:",
        parse_mode="Markdown"
    )

async def show_character(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    data = load_data()
    
    if str(user_id) not in data or not data[str(user_id)].get("characters"):
        await update.message.reply_text("❌ У тебя ещё нет персонажа. Нажми \"🎭 Создать персонажа\".")
        return
    
    char = data[str(user_id)]["characters"][-1]
    message = (
        f"📋 *Твой персонаж*\n\n"
        f"👤 *Имя:* {char['name']}\n"
        f"📝 *Описание:* {char['prompt']}\n"
        f"💬 *Первая реплика:* {char['first_post']}\n\n"
        f"💡 *Совет:* Напиши что-нибудь своему персонажу!"
    )
    
    keyboard = [[
        InlineKeyboardButton("🔄 Изменить реплику", callback_data="edit_first_post"),
        InlineKeyboardButton("✏️ Редактировать описание", callback_data="edit_prompt")
    ]]
    
    await update.message.reply_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# ==================== ОБРАБОТКА СООБЩЕНИЙ ====================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if not update.message or not update.message.text:
        return
    
    text = update.message.text.strip()
    
    # Обработка кнопок главного меню
    if text == "🎭 Создать персонажа":
        await create_character(update, context)
        return
    elif text == "📝 Мой персонаж":
        await show_character(update, context)
        return
    elif text == "💬 Общаться":
        await start_chat(update, context)
        return
    elif text == "❓ Помощь":
        await help_command(update, context)
        return
    
    # Машина состояний создания персонажа
    if user_id in user_states:
        state_data = user_states[user_id]
        state = state_data["state"]
        temp_data = state_data["temp_data"]
        
        if state == "waiting_name":
            temp_data["name"] = text
            user_states[user_id]["state"] = "waiting_prompt"
            await update.message.reply_text(
                f"✨ Отличное имя *{text}*!\n\n"
                "Шаг 2/3: Опиши персонажа *подробно*:\n"
                "- Характер, привычки\n"
                "- Внешность\n"
                "- Предыстория\n"
                "- Особенности речи",
                parse_mode="Markdown"
            )
        
        elif state == "waiting_prompt":
            temp_data["prompt"] = text
            user_states[user_id]["state"] = "waiting_generation_choice"
            
            await update.message.reply_text(
                f"📝 Описание сохранено!\n\n"
                "Шаг 3/3: Как создать первую реплику персонажа?",
                reply_markup=get_generation_choice_keyboard()
            )
        
        elif state == "waiting_manual_post":
            # Пользователь сам написал первую реплику
            temp_data["first_post"] = text
            await finish_character_creation(update, user_id, temp_data)
        
        return
    
    # Обычный чат с персонажем
    await handle_chat_message(update, user_id, text)

async def start_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    data = load_data()
    
    if str(user_id) not in data or not data[str(user_id)].get("characters"):
        await update.message.reply_text("❌ Сначала создай персонажа!")
        return
    
    char = data[str(user_id)]["characters"][-1]
    await update.message.reply_text(
        f"💬 *Начинаем общение с {char['name']}!*\n\n"
        f"Последняя реплика: *{char['first_post']}*\n\n"
        f"Напиши что-нибудь своему персонажу...",
        parse_mode="Markdown"
    )

async def handle_chat_message(update: Update, user_id: int, text: str):
    data = load_data()
    user_id_str = str(user_id)
    
    if user_id_str not in data or not data[user_id_str].get("characters"):
        await update.message.reply_text(
            "❌ У тебя ещё нет персонажа. Нажми \"🎭 Создать персонажа\".",
            reply_markup=get_main_keyboard()
        )
        return
    
    char = data[user_id_str]["characters"][-1]
    
    # Добавляем историю диалога
    if "chat_history" not in char:
        char["chat_history"] = []
    
    # Сохраняем сообщение пользователя
    char["chat_history"].append(f"Пользователь: {text}")
    
    # Ограничиваем историю (последние 6 сообщений)
    if len(char["chat_history"]) > 6:
        char["chat_history"] = char["chat_history"][-6:]
    
    # Создаём промпт с историей
    history_text = "\n".join(char["chat_history"][-4:])  # Берём последние 4 строки
    prompt = (
        f"Ты {char['name']}. {char['prompt']}\n\n"
        f"Твоя первая реплика была: \"{char['first_post']}\"\n\n"
        f"История диалога:\n{history_text}\n\n"
        f"Твой ответ (естественно, 1-3 предложения, в стиле персонажа):"
    )
    
    try:
        await update.message.chat.send_action(action="typing")
    except:
        pass
    
    reply = await generate_via_ollama(prompt)
    
    # Сохраняем ответ персонажа в историю
    char["chat_history"].append(f"{char['name']}: {reply}")
    save_data(data)
    
    # Кнопка перегенерации
    keyboard = [[InlineKeyboardButton("🔄 Перегенерировать", callback_data=f"regenerate_chat:{text}")]]
    await update.message.reply_text(
        f"**{char['name']}:** {reply}",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def finish_character_creation(update: Update, user_id: int, temp_data: dict):
    data = load_data()
    user_id_str = str(user_id)
    
    if user_id_str not in data:
        data[user_id_str] = {"characters": []}
    
    character = {
        "name": temp_data["name"],
        "prompt": temp_data["prompt"],
        "first_post": temp_data.get("first_post", "Привет!"),
        "created_at": os.path.getctime(DATA_FILE) if os.path.exists(DATA_FILE) else 0
    }
    
    data[user_id_str]["characters"].append(character)
    save_data(data)
    
    # Удаляем состояние
    if user_id in user_states:
        del user_states[user_id]
    
    message = (
        f"🎉 *Персонаж создан!*\n\n"
        f"👤 *Имя:* {character['name']}\n"
        f"📝 *Описание:* {character['prompt'][:100]}...\n"
        f"💬 *Первая реплика:* {character['first_post']}\n\n"
        f"Теперь можешь общаться с ним, нажав \"💬 Общаться\"!"
    )
    
    keyboard = [[InlineKeyboardButton("💬 Начать общение", callback_data="start_chat_now")]]
    
    await update.message.reply_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# ==================== ОБРАБОТКА КНОПОК ====================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if query.data == "generate_first":
        # Генерация первой реплики нейросетью
        if user_id in user_states:
            temp_data = user_states[user_id]["temp_data"]
            await query.message.edit_text("🤖 Генерирую первую реплику...")
            
            first_post = await generate_via_ollama(
                f"Ты персонаж по имени {temp_data['name']}. "
                f"Вот твое описание: {temp_data['prompt']}. "
                f"Напиши короткую приветственную реплику (1-2 предложения) от своего лица."
            )
            
            temp_data["first_post"] = first_post
            await finish_character_creation(update, user_id, temp_data)
    
    elif query.data == "write_manually":
        # Пользователь сам напишет реплику
        if user_id in user_states:
            user_states[user_id]["state"] = "waiting_manual_post"
            await query.message.edit_text(
                "✍️ *Напиши первую реплику персонажа сам:*\n\n"
                "Как твой персонаж представится? Что скажет в начале диалога?",
                parse_mode="Markdown"
            )
    
    elif query.data.startswith("regenerate_chat:"):
        # Перегенерация ответа в чате
        original_text = query.data.split(":", 1)[1]
        await query.message.edit_text("🔄 Перегенерирую ответ...")
        
        data = load_data()
        user_id_str = str(user_id)
        if user_id_str in data and data[user_id_str].get("characters"):
            char = data[user_id_str]["characters"][-1]
            
            # Ищем историю
            history = char.get("chat_history", [])
            if len(history) >= 2:
                # Берем предпоследнее сообщение пользователя
                user_msg = history[-2] if "Пользователь:" in history[-2] else original_text
            else:
                user_msg = original_text
            
            prompt = (
                f"Ты {char['name']}. {char['prompt']}\n\n"
                f"Пользователь пишет: {user_msg.replace('Пользователь: ', '')}\n"
                f"Твой ответ (по-другому, естественно):"
            )
            
            new_reply = await generate_via_ollama(prompt)
            
            # Обновляем последнюю реплику в истории
            if history and f"{char['name']}:" in history[-1]:
                history[-1] = f"{char['name']}: {new_reply}"
                char["chat_history"] = history
                save_data(data)
            
            keyboard = [[InlineKeyboardButton("🔄 Ещё раз", callback_data=query.data)]]
            await query.message.edit_text(
                f"**{char['name']}:** {new_reply}",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
    
    elif query.data == "edit_first_post":
        data = load_data()
        user_id_str = str(user_id)
        
        if user_id_str in data and data[user_id_str].get("characters"):
            user_states[user_id] = {
                "state": "editing_first_post",
                "temp_data": {"char_index": -1}
            }
            await query.message.edit_text("✏️ Напиши новую первую реплику для персонажа:")
    
    elif query.data == "edit_prompt":
        data = load_data()
        user_id_str = str(user_id)
        
        if user_id_str in data and data[user_id_str].get("characters"):
            user_states[user_id] = {
                "state": "editing_prompt",
                "temp_data": {"char_index": -1}
            }
            await query.message.edit_text("✏️ Напиши новое описание персонажа:")
    
    elif query.data == "start_chat_now":
        await start_chat(update, context)

# ==================== ЗАПУСК БОТА ====================
def main():
    logging.basicConfig(
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        level=logging.INFO
    )
    
    application = ApplicationBuilder().token(TOKEN).build()
    
    # Обработчики команд
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("create", create_character))
    application.add_handler(CommandHandler("character", show_character))
    
    # Обработчики сообщений и кнопок
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(button_callback))
    
    print("=" * 50)
    print("🤖 Character Forge Bot запущен!")
    print("=" * 50)
    
    application.run_polling()

if __name__ == "__main__":
    main()