# -*- coding: utf-8 -*-
import discord
from discord.ext import commands
from commands.config import DISCORD_TOKEN, MISTRAL_API_KEY, MISTRAL_API_URL, TEST_GUILD_ID
from profile import BOT_DESCRIPTION
import json
import os
import logging
import asyncio

# === 日誌設定 ===
logging.basicConfig(level=logging.INFO)

# === Discord Intents ===
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

@bot.event
async def on_error(event_method, *args, **kwargs):
    # 這個 handler 不會取代具體的錯誤處理，但會將未捕捉的例外記錄起來以便調查
    logging.exception("Unhandled exception in event %s: args=%s kwargs=%s", event_method, args, kwargs)

# === 載入自訂模組 ===
from commands import register_commands  

# === 初始化 bot 資料結構 ===
bot.warnings = {}
bot.appeals = {}
bot.notifications = {}
bot.tickets = {}
bot.setup_config = {}

# === 載入 JSON 檔案 ===
if os.path.exists("tickets.json"):
    with open("tickets.json", "r", encoding="utf-8") as f:
        bot.tickets = json.load(f)

if os.path.exists("warnings.json"):
    with open("warnings.json", "r", encoding="utf-8") as f:
        bot.warnings = json.load(f)

@bot.event
async def on_ready():
    print(f"{bot.user} 已上線")
    await register_commands(bot, TEST_GUILD_ID)  


# === 啟動 Bot ===
def main():
    try:
        asyncio.run(bot.start(DISCORD_TOKEN))
    except KeyboardInterrupt:
        print("👋 Bot 已關閉")

if __name__ == "__main__":
    main()
