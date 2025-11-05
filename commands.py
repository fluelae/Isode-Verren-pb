# -*- coding: utf-8 -*-

import re
import discord
from discord.ext import commands
from discord import app_commands
from discord.ui import View
from discord.ui import View, Button
from datetime import datetime, timedelta
import json
import os
import asyncio # 用於異步操作
import uuid
import traceback
from commands.config import DISCORD_TOKEN, RULES_CHANNEL_ID, NOTIFY_ROLE_IDS, ADMIN_ROLE_IDS, TICKET_OVERVIEW_CHANNEL_ID, TICKET_CATEGORY_ID 
from commands.config import OPENAI_API_KEY,DEEPSEEK_API_KEY
from profile import BOT_DESCRIPTION
import openai
from openai import OpenAI
from dotenv import load_dotenv
import aiohttp
#import torch
#import torch.nn.functional as F
#from transformers import AutoTokenizer, AutoModelForSequenceClassification

# 初始化 HuggingFace 模型（這裡用的是 "unitary/toxic-bert" 作為例子）
#tokenizer = AutoTokenizer.from_pretrained("unitary/toxic-bert")
#model = AutoModelForSequenceClassification.from_pretrained("unitary/toxic-bert")



# --- Bot 初始化設定 ---
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.guilds = True
intents.messages = True



# 修改這一行，使用 discord.Bot 以支援斜線指令
#bot = commands.Bot(command_prefix='$kd ', intents=intents)

# --- 檔案路徑設定 ---
WARNINGS_FILE = "warnings.json"
APPEALS_FILE = "appeals.json" # 這個檔案可能不會再直接用到，但保留以防舊資料
NOTIFICATIONS_FILE = "notifications.json"
TICKETS_FILE = "tickets.json" # 新增：工單資料檔案
ROLE_BUTTON_MESSAGES_FILE = "role_button_messages.json"

# --- 儲存/載入身分組按鈕訊息的輔助函式 ---
def save_role_button_message(message_id, role_ids, button_texts=None):
    folder = os.path.dirname(ROLE_BUTTON_MESSAGES_FILE)
    if folder and not os.path.exists(folder):
        os.makedirs(folder, exist_ok=True)
    data = {}
    try:
        if os.path.exists(ROLE_BUTTON_MESSAGES_FILE):
            with open(ROLE_BUTTON_MESSAGES_FILE, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                except Exception as e:
                    print(f"讀取 role_button_messages.json 失敗: {e}")
                    data = {}
        data[str(message_id)] = {
            "role_ids": role_ids,
            "button_texts": button_texts or []
        }
        with open(ROLE_BUTTON_MESSAGES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"寫入 role_button_messages.json 失敗: {e}")

def load_role_button_messages():
    if os.path.exists(ROLE_BUTTON_MESSAGES_FILE):
        with open(ROLE_BUTTON_MESSAGES_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return {}
    return {}

# --- 載入資料的輔助函式 ---
def load_data(file_path):
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                print(f"警告: {file_path} 檔案內容損壞或為空，將初始化為空。")
                return {}
    return {}

def register_commands(bot):
    # 防止重複註冊所有斜線指令
    registered_names = {cmd.name for cmd in bot.tree.get_commands()}
    for cmd_name in [
        "rolebutton", "newticket", "post_rules", "rules", "reducewarning",
        "warn", "viewtickets", "claimticket", "close", "setupbot"
    ]:
        if cmd_name in registered_names:
            print(f"⚠️ 指令 '{cmd_name}' 已註冊，跳過註冊")
            return

    # ✅ 初始化資料屬性
    bot.warnings = load_data(WARNINGS_FILE)
    bot.appeals = load_data(APPEALS_FILE)
    bot.notifications = load_data(NOTIFICATIONS_FILE)
    bot.tickets = load_data(TICKETS_FILE)

    # 新增：儲存 setupbot 設定
    bot.setup_config = {}

    # 防止重複註冊指令
    if any(cmd.name == "rolebutton" for cmd in bot.tree.get_commands()):
        print("⚠️ 指令 'rolebutton' 已註冊，跳過註冊")
        return

# --- Discord 頻道與角色 ID 設定 ---
# 請替換為你實際的 Discord 頻道、類別和角色 ID
# 你可以在 Discord 中，對頻道、類別或角色點擊右鍵 -> 複製 ID 來獲取



# --- 群規內容（固定） ---
RULES_CONTENT_PT1 = """
# 芳華園社群規範


歡迎加入芳華園！


為了營造友善、和諧、安全的交流環境，請所有成員詳閱以下群組規範，並共同維護這個空間的秩序與品質。


---------------------------------------------


# 一、📜 管理權限與決策


1-1 **最高裁決權**：服主與管理員對群組內所有事務擁有最終裁決與否決權，包括頻道管理、角色配置、行為處理等。
1-2 **管理團隊判斷**：對於任何爭議事件或模糊地帶，將根據群組整體利益與群規精神作出判斷。
1-3 **違規處置**：視違規情節輕重，管理團隊有權採取警告、禁言、踢除、封鎖、舉報等措施。


---------------------------------------------


# 二、🤝 社群互動與基本禮儀


2-1 **友善交流**：請尊重每位成員，避免挑釁、人身攻擊、陰陽怪氣、諷刺嘲諷等不當言論。
2-2 **停止不適話題**：如有人表示不適，請立刻停止並轉換話題，勿硬拗或繼續挑釁。
2-3 **暱稱與頭像**：不得使用不雅、性暗示、仇恨、惡意模仿他人等內容，違者將要求立即更改，屢犯者禁言。
2-4 **語言使用**：請保持語言清晰、禮貌，嚴禁使用粗俗語言、人身攻擊或仇恨用詞。
2-5 **禁止私訊騷擾**：未經同意主動私訊打擾他人視為騷擾行為，經檢舉屬實者直接禁言或踢除。


---------------------------------------------


# 三、🚫 嚴禁不當內容


3-1 **惡意攻擊與騷擾**：任何羞辱、威脅、網路霸凌皆屬嚴重違規，將直接警告或封鎖。
3-2 **歧視與仇恨言論**：零容忍政策，涉及種族、宗教、性別、殘障等歧視，將直接禁言或踢除。
3-3 **恐怖與血腥內容**：禁止分享任何恐怖、血腥、噁心、極端暴力圖文影音。
3-4 **色情與限制級內容**：
    3-4-1 全面禁止
    3-4-2 若急切需要解決生理需求，請至⁠⌈🎪 歡樂組 🇰🇵⌋頻道。
3-5 **隱私侵犯**：
    3-5-1 嚴禁分享他人地址、電話、社群帳號等。
3-6 **虛假資訊與煽動**：
    3-6-1 禁止散布未經查證的謠言、恐慌性資訊。
    3-6-2 散播假消息導致後果者將被禁言並記警告。


---------------------------------------------


# 四、⚖ 敏感話題限制


4-1 **避免爭議話題**：請勿在群內討論政治、宗教、戰爭、民族仇恨、極端主義等。
4-2 **尊重多元觀點**：保持中立與尊重，避免主觀情緒與偏激爭辯。
4-3 **管理介入**：管理員有權強制終止任何爭議性討論，違者禁言。


---------------------------------------------


# 五、📢 商業與抄襲禁止


5-1 **嚴禁商業行為**：
    5-1-1 未經許可不得推銷商品、服務或外部活動。
    5-1-2 禁止張貼他群邀請連結、YT/Twitch/FB 等平台廣告。
5-2 **嚴禁私下交易**：本群不負擔任何因私下交易產生的糾紛責任。
5-3 **抄襲與侵權**：
    5-3-1 未經同意請勿仿造本群架構、文案、規範等。
    5-3-2 若發現侵權將採舉報與必要法律程序處理。


---------------------------------------------


# 六、🔧 群組秩序與行為


6-1 **糾紛處理**：若發生衝突，請理性私訊解決，勿公開爭吵。若無法解決可聯絡管理員。
6-2 **禁止洗版洗頻**：
    6-2-1 禁止短時間大量重複貼文、貼圖、表情或標記。
    6-2-2 請善用「訊息編輯」功能補充資訊。
6-3 **標記使用原則**：
    6-3-1 非緊急不得使用 @everyone/@here 標記。
    6-3-2 不得濫用標記管理員或身分組以引起注意。
6-4 **組隊與討論規則**：
    6-4-1 組隊資訊請集中、明確，避免重複發文。
    6-4-2 請善用討論串或申請臨時頻道。
6-5 **假冒與玩門行為**：
    6-5-1 假冒管理員或他人將立即封鎖。
    6-5-2 24 小時內連續三次進出群者視為「玩門」，將警告或踢除。


---------------------------------------------


# 七、🔒 安全與法律責任


7-1 **遵守 Discord 條款與社群準則**：任何違反 Discord 規定者將依情節處分並上報。
7-2 **禁止惡意程式與連結**：釣魚連結、病毒程式、非法外掛一律永久封鎖。
7-3 **帳號安全責任**：
    7-3-1 請妥善管理個人帳號，遭盜用發布違規訊息者須自負責任。
7-4 **積極舉報與建議**：若有建議或違規舉報，歡迎私訊管理員或服主，保護你我的空間。


---------------------------------------------

# 八、💀反內鬼條款（潛伏者處置守則）
本群嚴禁任何蓄意破壞、暗中洩密或滲透之行為。違者將毫不留情永久封鎖，並公示帳號以儆效尤。

8-1 **禁止截圖外流** :
    8-1-1 未經同意，不得將群內對話、圖片、內容外傳、截圖或張貼至其他社群媒體、群組。
    8-1-2 違規處分：永久封鎖，並公告帳號與違規事實。

8-2 **禁止散播謠言或扭曲事實** :
    8-2-1 包含曲解群組對話內容、故意誤導其他人對成員或管理者產生誤解。
    8-2-2 違規處分：警告一次即永久封鎖。

8-3 **禁止潛伏觀察、惡意收集資訊** :
    8-3-1 長期潛水、僅在特定時間出現收集言論紀錄，並將訊息回報他處者。
    8-3-2 違規處分：發現即永久封鎖，視情節回報 Discord 官方。

8-4 **禁止利用分身或代號假裝新用戶滲透** :
    8-4-1 包含使用小號試圖測試規則底線、引戰、挖掘成員或內部資訊。
    8-4-2 違規處分：一經查證，主帳與分身一併封鎖，禁止回歸。

8-5 **禁止煽動其他成員對立或意圖瓦解管理系統** :
    8-5-1 包含鼓動成員對抗管理、抹黑管理制度、密謀出走另立群組等。
    8-5-2 違規處分：即刻永久封鎖，並公告全體成員警戒。

8-6 **拒絕惡意爆料與陰謀論** :
    8-6-1 提交「未經證實」的私訊截圖、爆料對話內容，意圖影響群內氛圍者。
    8-6-2 違規處分：立即刪除並禁言7日，惡意重犯永久封鎖。

8-7 **鼓勵舉報內鬼，保障舉報者匿名** :
    8-7-1 本群設有舉報管道，歡迎提供可疑帳號截圖、對話紀錄，經查證屬實者將列為「守園功臣」。
    8-7-2 舉報成功者可獲特別身分組或獎勵機會，群組將保護舉報者匿名性。

---------------------------------------------

# 九、😶私訊與騷擾規範
本群尊重每位成員的個人空間與安全，嚴禁任何形式的私訊騷擾、無故打擾或帶有惡意目的的接觸。違者將依情節輕重處分，絕不寬貸。

9-1 **禁止未經允許私訊他人** :
    9-1-1 除非彼此明確同意或有活動需求，否則請勿主動私訊其他成員。
    9-1-2 違規處分：初犯警告並提醒，屢犯將禁言3日或直接封鎖。

9-2 **嚴禁任何形式的騷擾與糾纏** :
    9-2-1 包括反覆私訊、情緒勒索、索求照片、追問私人問題、性暗示、曖昧挑逗、騷擾訊息等。
    9-2-2 違規處分：一經查證直接永久封鎖，必要時保留法律追訴權。

9-3 **禁止以私訊進行引戰或挑撥離間** :
    9-3-1 在私訊中煽動他人攻擊成員或管理團隊、散播謠言、製造矛盾等皆屬重大違規。
    9-3-2 違規處分：直接永久封鎖，並公告違規內容。

9-4 **嚴禁在私訊中從事商業行為或推銷** :
    9-4-1 包括推銷產品、傳銷、代購、收款、分享廣告連結等。
    9-4-2 違規處分：立即永久封鎖並舉報 Discord 官方。

9-5 **尊重拒絕與封鎖權利** :
    9-5-1 任一成員表明「不希望被私訊」或已封鎖對方，請立即停止任何形式的聯繫。
    9-5-2 違規處分：違反者禁言7日，屢犯封鎖。

9-6 **鼓勵私訊騷擾舉報，匿名保護** :
    9-6-1 若您遭遇任何形式的私訊騷擾，請保留截圖並私訊管理員，我們會立即處理並保障您的匿名性。
    9-6-2 經查證屬實，違規者將永久封鎖，舉報者不會被公開身份。

---------------------------------------------

# 十、📜 規範更新與接受條款

本群規範將不定期更新，所有成員需主動關注並遵守最新規範。若有異議或建議，歡迎隨時提出。
加入本群即表示您已閱讀、理解並同意遵守以上所有規範條款。感謝您的配合與支持！
---------------------------------------------

"""
RULES_CONTENT_PT2 = """
# ❗ 警告制度說明（五次制）


為了維護社群秩序與成員安全，芳華園實施警告制度。每位成員在違規後將收到警告，累積到一定次數後將面臨處分。


違規將依警告次數逐級處分，滿 5 次將永久封鎖。
表現良好滿 30 日可申請減警告。


---------------------------------------------


# ⚠ 警告與處分對照表


| 警告次數 | 處分內容 |
|-----------|----------|
| 第 1 次    | 禁言 1 小時 + 管理記錄 |
| 第 2 次    | 禁言 7 小時 + 正式警告 |
| 第 3 次    | 禁言 3 日 + 加入觀察名單 |
| 第 4 次    | 禁言 7 日 + 限制功能 |
| 第 5 次    | 禁言 14 日 + 限制功能 |


# ✅ 減警制度


- 若成員在違規後 **30 天內持續表現良好**，可向管理員申請減去一次警告。
- 管理團隊將視參與程度、態度與回饋狀況，決定是否通過申請。


# 🛑 不適用減警的行為


以下違規將直接處分，不適用減警：
- 騷擾、攻擊、性暗示、洗頻
- 散佈個資、假冒管理員、內鬼引流
- 色情、暴力、非法連結、釣魚網站


---------------------------------------------

💡 **小提醒**：芳華園是大家共同經營的空間，請一起珍惜與守護，讓我們在安心愉快的環境中交流與成長！

---------------------------------------------


"""







def register_commands(bot):

    # 如果已經註冊過就不要重複註冊
    if any(cmd.name == "warn" for cmd in bot.tree.get_commands()):
        print("⚠️ 指令 'warn' 已註冊，跳過註冊")
        return

    bot.warnings = load_data(WARNINGS_FILE)
    bot.appeals = load_data(APPEALS_FILE)
    bot.notifications = load_data(NOTIFICATIONS_FILE)
    bot.tickets = load_data(TICKETS_FILE)


    def save_data(bot):
        with open(WARNINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(bot.warnings, f, indent=4, ensure_ascii=False)
        with open(APPEALS_FILE, "w", encoding="utf-8") as f:
            json.dump(bot.appeals, f, indent=4, ensure_ascii=False)
        with open(NOTIFICATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(bot.notifications, f, indent=4, ensure_ascii=False)
        with open(TICKETS_FILE, "w", encoding="utf-8") as f:
            json.dump(bot.tickets, f, indent=4, ensure_ascii=False)

    class TicketChannelView(View):
        def __init__(self, ticket_id):
            super().__init__(timeout=None)
            self.ticket_id = ticket_id

        @discord.ui.button(label="結案工單", style=discord.ButtonStyle.danger, custom_id="close_ticket")
        async def close_button_callback(self, interaction: discord.Interaction, button: Button):
            if not interaction.user.guild_permissions.administrator and not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
                if not interaction.response.is_done():
                    await interaction.response.send_message("❌ 你沒有權限結案工單。", ephemeral=True)
                else:
                    await interaction.followup.send("❌ 你沒有權限結案工單。", ephemeral=True)
                return

            ticket_data = bot.tickets.get(self.ticket_id)
            if not ticket_data or ticket_data.get('status') == 'closed':
                if not interaction.response.is_done():
                    await interaction.response.send_message("❌ 此工單已被結案或不存在。", ephemeral=True)
                else:
                    await interaction.followup.send("❌ 此工單已被結案或不存在。", ephemeral=True)
                return
            
            # 標記工單為已關閉
            ticket_data['status'] = 'closed'
            ticket_data['closed_by'] = interaction.user.id
            ticket_data['closed_date'] = datetime.utcnow().isoformat()
            save_data(bot)

            # 發送結案確認訊息
            if not interaction.response.is_done():
                await interaction.response.send_message(f"✅ 工單已結案。頻道將在 5 秒後刪除。", ephemeral=False)
            else:
                await interaction.followup.send(f"✅ 工單已結案。頻道將在 5 秒後刪除。", ephemeral=False)
            
            # 通知請求者
            requester_id = ticket_data.get('requester_id')
            requester_member = interaction.guild.get_member(requester_id)
            if requester_member:
                try:
                    await requester_member.send(f"你的工單 '{ticket_data['title']}' 已由管理員 {interaction.user.display_name} 結案。感謝你的耐心等待！")
                except discord.Forbidden:
                    print(f"無法私訊用戶 {requester_member.name} (ID: {requester_id}) 關於工單結案資訊。")

            # 刪除工單頻道
            ticket_channel = interaction.channel
            await asyncio.sleep(5) # 等待 5 秒讓用戶看到確認訊息
            try:
                await ticket_channel.delete(reason=f"工單已結案 (由 {interaction.user.display_name} 結案)")
            except discord.Forbidden:
                print(f"無法刪除工單頻道 {ticket_channel.name} (ID: {ticket_channel.id})，請檢查 Bot 權限。")
                if not interaction.response.is_done():
                    await interaction.response.send_message(f"❌ 無法刪除工單頻道。請手動刪除此頻道: {ticket_channel.mention}")
                else:
                    await interaction.followup.send(f"❌ 無法刪除工單頻道。請手動刪除此頻道: {ticket_channel.mention}")

    # --- 事件處理 ---

    @bot.event
    async def on_command_error(ctx, error):
        from discord.ext import commands  # 確保這裡的 commands 是正確的模組
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ 缺少必要的參數。請檢查指令格式。\n用法範例：`{ctx.prefix}{ctx.command.name} {ctx.command.signature}`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ 參數格式不正確。請檢查輸入是否有效。")
        elif isinstance(error, commands.CommandNotFound):
            pass
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send(f"❌ 你沒有執行此指令所需的權限。")
        elif isinstance(error, commands.BotMissingPermissions):
            await ctx.send(f"❌ 我沒有執行此操作所需的權限。請檢查我的角色權限。")
        else:
            print(f"發生未預期的錯誤: {error}")
            await ctx.send(f"❌ 發生了未預期的錯誤: {error}")


    # 持久化 View，讓 Bot 重啟後按鈕仍然有效 (在 on_ready 中註冊)
    class TicketOverviewView(View):
        def __init__(self, ticket_id: str, requester_id: int):
            super().__init__(timeout=None)
            self.ticket_id = ticket_id
            self.requester_id = requester_id

        @discord.ui.button(label="接手工單", style=discord.ButtonStyle.primary, custom_id="claim_ticket")
        async def claim_button_callback(self, interaction: discord.Interaction, button: Button):
            if not interaction.user.guild_permissions.administrator and not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
                await interaction.response.send_message("❌ 你沒有權限接手工單。", ephemeral=True)
                return

            ticket_data = bot.tickets.get(self.ticket_id)
            if not ticket_data or ticket_data.get('status') != 'pending':
                await interaction.response.send_message("❌ 此工單已被處理或不存在。", ephemeral=True)
                return

            # 更新工單狀態和處理者
            ticket_data['status'] = 'claimed'
            ticket_data['claimed_by'] = interaction.user.id
            ticket_data['claimed_date'] = datetime.utcnow().isoformat()
            save_data(bot)

            # 更新總覽訊息
            embed = interaction.message.embeds[0]
            embed.color = discord.Color.orange()
            # 修正：如果沒有欄位則新增，有欄位則覆蓋
            if len(embed.fields) > 0:
                embed.set_field_at(0, name="狀態", value=f"**已接手** (由 {interaction.user.mention} 處理中)", inline=False)
            else:
                embed.add_field(name="狀態", value=f"**已接手** (由 {interaction.user.mention} 處理中)", inline=False)
            embed.add_field(name="工單頻道", value=f"<#{ticket_data['channel_id']}>", inline=False)
            
            self.clear_items() # 移除接手按鈕
            await interaction.response.edit_message(embed=embed, view=self)

            # 調整工單頻道權限
            ticket_channel = bot.get_channel(ticket_data['channel_id'])
            if ticket_channel:
                requester_member = ticket_channel.guild.get_member(self.requester_id)
                claimer_member = interaction.user

                # 移除 @everyone 的查看權限 (如果類別沒有繼承好)
                await ticket_channel.set_permissions(ticket_channel.guild.default_role, read_messages=False)
                
                # 確保請求者和接手者有權限
                if requester_member:
                    await ticket_channel.set_permissions(requester_member, read_messages=True, send_messages=True)
                await ticket_channel.set_permissions(claimer_member, read_messages=True, send_messages=True)
                
                # 通知工單頻道
                ticket_embed = discord.Embed(
                    title="✅ 工單已被接手",
                    description=f"此工單已由 {claimer_member.mention} 接手處理。\n\n請耐心等待管理員回覆。",
                    color=discord.Color.orange()
                )
                # 工單頻道訊息帶有 TicketChannelView（含結案按鈕）
                ticket_channel_view = TicketChannelView(self.ticket_id)
                await ticket_channel.send(embed=ticket_embed, view=ticket_channel_view)

                # 通知請求者工單已被接手
                try:
                    if requester_member:
                        await requester_member.send(f"你的工單 '{ticket_data['title']}' 已由管理員 {claimer_member.display_name} 接手。請到 {ticket_channel.mention} 頻道查看。")
                except discord.Forbidden:
                    print(f"無法私訊用戶 {requester_member.name} (ID: {self.requester_id}) 關於工單接手資訊。")
            else:
                await interaction.response.send_message("❌ 無法找到工單頻道，請手動確認處理。", ephemeral=True)

    # --- 事件處理 ---

    @bot.event
    async def on_command_error(ctx, error):
        from discord.ext import commands  # 確保這裡的 commands 是正確的模組
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ 缺少必要的參數。請檢查指令格式。\n用法範例：`{ctx.prefix}{ctx.command.name} {ctx.command.signature}`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ 參數格式不正確。請檢查輸入是否有效。")
        elif isinstance(error, commands.CommandNotFound):
            pass
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send(f"❌ 你沒有執行此指令所需的權限。")
        elif isinstance(error, commands.BotMissingPermissions):
            await ctx.send(f"❌ 我沒有執行此操作所需的權限。請檢查我的角色權限。")
        else:
            print(f"發生未預期的錯誤: {error}")
            await ctx.send(f"❌ 發生了未預期的錯誤: {error}")

    # 斜線指令：警告成員
    @bot.tree.command(name="warn", description="對成員發出警告（達 5 次會自動停權）")
    async def warn(interaction: discord.Interaction, member: discord.Member, reason: str):
        def ensure_bot_data():
            if not hasattr(bot, "warnings"):
                bot.warnings = {}
            if not hasattr(bot, "notifications"):
                bot.notifications = {}
        ensure_bot_data()
        if not interaction.user.guild_permissions.kick_members:
            await interaction.response.send_message("❌ 你沒有執行此指令所需的權限。", ephemeral=True)
            return
        if member.bot:
            await interaction.response.send_message("❌ 無法警告 Bot 帳號。", ephemeral=True)
            return
        if member == interaction.user:
            await interaction.response.send_message("❌ 你不能警告自己。", ephemeral=True)
            return
        if interaction.user.top_role <= member.top_role and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("❌ 你不能警告權限等於或高於你的成員。", ephemeral=True)
            return

        guild_id = str(interaction.guild.id)
        user_id = str(member.id)

        if guild_id not in bot.warnings:
            bot.warnings[guild_id] = {}
        if user_id not in bot.warnings[guild_id]:
            bot.warnings[guild_id][user_id] = []

        bot.warnings[guild_id][user_id].append({
            "reason": reason,
            "date": datetime.utcnow().isoformat(),
            "moderator_id": interaction.user.id
        })
        save_data(bot)
        count = len(bot.warnings[guild_id][user_id])

        mentions = [interaction.guild.get_role(role_id).mention for role_id in NOTIFY_ROLE_IDS if interaction.guild.get_role(role_id)]
        mention_text = " ".join(mentions)

        await interaction.response.send_message(
            f"⚠️ 已警告 {member.mention}\n理由：**{reason}**\n目前警告次數：**{count}/5**\n{mention_text}"
        )

        if guild_id not in bot.notifications:
            bot.notifications[guild_id] = []
        bot.notifications[guild_id].append({
            "timestamp": datetime.utcnow().isoformat(),
            "type": "warn",
            "warned_user_id": user_id,
            "reason": reason,
            "warn_count": count,
            "moderator_id": interaction.user.id
        })
        save_data(bot)

        if count >= 5:
            try:
                await member.ban(reason="達到 5 次警告，自動停權 (by Bot)")
                await interaction.followup.send(f"⛔ {member.mention} 已達 **5** 次警告，已自動停權。")
            except discord.Forbidden:
                await interaction.followup.send(f"❌ 我沒有足夠的權限來停權 {member.mention}。請將我的角色放在比他們更高的位置。")
            except Exception as e:
                await interaction.followup.send(f"❌ 停權失敗: {e}")


    @bot.tree.command(name="reducewarning", description="減少某位成員的警告（管理員專用）")
    @app_commands.describe(
        member="要減少警告的成員",
        which="要移除的警告編號，輸入 'all' 可全部移除"
    )
    @app_commands.checks.has_permissions(kick_members=True)
    async def reducewarning(interaction: discord.Interaction, member: discord.Member, which: str):
        guild_id = str(interaction.guild.id)
        user_id = str(member.id)

        # 確保資料存在
        if guild_id not in bot.warnings or user_id not in bot.warnings[guild_id]:
            await interaction.response.send_message(f"❌ 該用戶 `{member.display_name}` 沒有任何警告紀錄。", ephemeral=True)
            return

        user_warnings = bot.warnings[guild_id][user_id]

        if which.lower() == "all":
            removed_count = len(user_warnings)
            bot.warnings[guild_id][user_id] = []
            save_data(bot)
            await interaction.response.send_message(f"✅ 已移除 {member.mention} 的 **全部 {removed_count} 則警告**。", ephemeral=True)
        else:
            try:
                index = int(which) - 1
                if index < 0 or index >= len(user_warnings):
                    raise ValueError
            except ValueError:
                await interaction.response.send_message(f"❌ 無效的警告編號。請輸入有效數字或 `all`。", ephemeral=True)
                return

            removed = user_warnings.pop(index)
            save_data(bot)
            await interaction.response.send_message(
                f"✅ 已移除 {member.mention} 的第 {index+1} 則警告。\n**理由:** {removed['reason']}", ephemeral=True
            )


    # 斜線指令：查詢警告
    @bot.tree.command(name="warnings", description="查看成員的警告紀錄")
    async def warnings(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        guild_id = str(interaction.guild.id)
        user_id = str(member.id)

        if guild_id not in bot.warnings or user_id not in bot.warnings[guild_id] or not bot.warnings[guild_id][user_id]:
            await interaction.response.send_message(f"✅ {member.mention} 沒有警告紀錄。", ephemeral=True)
            return

        warns = bot.warnings[guild_id][user_id]
        embed = discord.Embed(title=f"{member.display_name} 的警告紀錄 ({len(warns)} 次)", color=discord.Color.orange())
        embed.set_thumbnail(url=member.avatar.url if member.avatar else member.default_avatar.url)

        for i, w in enumerate(warns, 1):
            try:
                warn_date = datetime.fromisoformat(w['date']).strftime('%Y-%m-%d %H:%M UTC')
            except ValueError:
                warn_date = w['date']

            moderator_info = "未知管理員"
            if 'moderator_id' in w:
                moderator = interaction.guild.get_member(w['moderator_id'])
                moderator_info = moderator.display_name if moderator else f"ID: {w['moderator_id']}"

            embed.add_field(
                name=f"警告 {i}",
                value=f"**時間:** {warn_date}\n**理由:** {w['reason']}\n**操作者:** {moderator_info}",
                inline=False
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # 斜線指令：開立工單
    @bot.tree.command(name="newticket", description="開立新的工單（私密頻道，管理員可接手和結案）")
    async def newticket(interaction: discord.Interaction, title: str):
        config = getattr(bot, "setup_config", None)
        if not config or not config.get("ticket_category_id") or not config.get("ticket_overview_channel_id"):
            await interaction.response.send_message("❌ 尚未完成 setupbot 設定，請先執行 /setupbot。", ephemeral=True)
            return
        if len(title) > 100:
            await interaction.response.send_message("❌ 工單標題過長，請簡潔扼要，限制在 100 字元內。")
            return
        guild = interaction.guild
        requester = interaction.user
        guild_id = str(guild.id)
        ticket_id = str(uuid.uuid4())  # 生成唯一的工單 ID

        ticket_category = guild.get_channel(config["ticket_category_id"])
        overview_channel = guild.get_channel(config["ticket_overview_channel_id"])
        if not ticket_category:
            await interaction.response.send_message(f"❌ 找不到工單類別 (ID: {config['ticket_category_id']})。請重新執行 /setupbot 設定。")
            return
        if not overview_channel:
            await interaction.response.send_message(f"❌ 找不到工單總覽頻道 (ID: {config['ticket_overview_channel_id']})。請重新執行 /setupbot 設定。")
            return

        # 防止用戶重複開立未處理的工單 (可選功能，但避免混亂)
        for tid, data in bot.tickets.items():
            if data.get('requester_id') == requester.id and data.get('status') in ['pending', 'claimed']:
                existing_channel = guild.get_channel(data.get('channel_id'))
                if existing_channel:
                    await interaction.response.send_message(f"你已有一個正在處理中的工單：{existing_channel.mention}。請等待該工單處理完畢或聯絡管理員。")
                else: # 如果頻道不見了，自動清理舊工單狀態
                    data['status'] = 'invalid'
                    save_data(bot)


        # 創建新的工單頻道
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False), # 預設關閉所有人閱讀權限
            requester: discord.PermissionOverwrite(read_messages=True, send_messages=True, embed_links=True, attach_files=True), # 請求者權限
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True, manage_permissions=True) # Bot 權限
        }
        # 賦予管理員角色查看權限
        for role_id in ADMIN_ROLE_IDS:
            admin_role = guild.get_role(role_id)
            if admin_role:
                overwrites[admin_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        try:
            ticket_channel_name = f"工單-{requester.name}-{datetime.now().strftime('%m%d')}"
            ticket_channel = await guild.create_text_channel(
                ticket_channel_name,
                category=ticket_category,
                overwrites=overwrites,
                topic=f"來自 {requester.display_name} 的工單：{title}"
            )
        except discord.Forbidden:
            await interaction.response.send_message(f"❌ 我沒有足夠的權限在 `{ticket_category.name}` 類別下創建頻道。請檢查我的權限。")
            return
        except Exception as e:
            await interaction.response.send_message(f"❌ 創建工單頻道失敗: {e}")
            return

        # 工單總覽訊息@管理員身分組
        admin_role_id = config.get("admin_role_id")
        admin_mention = f"<@&{admin_role_id}>" if admin_role_id else "@here"
        overview_embed = discord.Embed(
            title=f"📝 新工單已開立：{title}",
            description=f"**請求者:** {requester.mention} (ID: {requester.id})\n"
                        f"**開立時間:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n"
                        f"**狀態:** **待接手**",
            color=discord.Color.blue()
        )
        overview_embed.set_footer(text=f"工單ID: {ticket_id}")

        try:
            overview_message = await overview_channel.send(
                content=f"{admin_mention} 有一個新的工單！",
                embed=overview_embed,
                view=TicketOverviewView(ticket_id, requester.id)
            )
        except discord.Forbidden:
            await interaction.response.send_message(f"❌ 我沒有足夠的權限在 {overview_channel.mention} 頻道發送訊息。請檢查我的權限。")
            await ticket_channel.delete(reason="無法在總覽頻道發送訊息，自動刪除工單頻道。")
            return
        except Exception as e:
            await interaction.response.send_message(f"❌ 發送工單總覽訊息失敗: {e}")
            await ticket_channel.delete(reason="發送總覽訊息失敗，自動刪除工單頻道。")
            return

        # 儲存工單資料
        bot.tickets[ticket_id] = {
            "guild_id": guild_id,
            "requester_id": requester.id,
            "title": title,
            "created_date": datetime.utcnow().isoformat(),
            "status": "pending", # pending, claimed, closed
            "channel_id": ticket_channel.id,
            "overview_message_id": overview_message.id,
            "claimed_by": None,
            "claimed_date": None,
            "closed_by": None,
            "closed_date": None
        }
        save_data(bot)

        # 在新創建的工單頻道中發送歡迎訊息
        welcome_embed = discord.Embed(
            title="🌟 歡迎來到你的工單頻道！",
            description=f"{requester.mention} 你已成功開立工單：**{title}**\n\n"
                        "請在此頻道詳細說明你的問題或請求，管理員稍後會接手處理。\n\n"
                        "**請注意：**\n"
                        "1. 請耐心等待，勿重複發送工單。\n"
                        "2. 請清晰說明你的問題，提供必要的截圖或資訊。\n"
                        "3. 結束後，管理員會將工單結案並刪除此頻道。",
            color=discord.Color.blue()
        )
        welcome_message = await ticket_channel.send(embed=welcome_embed) # 這條訊息沒有按鈕，所以不需要View

        await interaction.response.send_message(f"✅ 你的工單已成功開立，請前往 {ticket_channel.mention} 頻道查看和說明。")

    @newticket.error
    async def newticket_error(interaction: discord.Interaction, error):
        if isinstance(error, commands.CommandOnCooldown):
            remaining = int(error.retry_after)
            await interaction.followup.send(f"❌ 你冷卻了！請在 {remaining} 秒後再試。")
            return  # ← 記得加 return，冷卻處理完就不用繼續下面了

        try:
            if interaction.response.is_done():
                await interaction.followup.send(f"❌ 開立工單時發生錯誤: {error}")
            else:
                await interaction.response.send_message(f"❌ 開立工單時發生錯誤: {error}", ephemeral=True)
        except Exception as e:
            print(f"⚠️ 發送錯誤訊息時也失敗了：{e}")
            
    # 斜線指令：查看所有活躍工單
    @bot.tree.command(name="viewtickets", description="查看所有活躍工單（管理員專用）")
    @commands.has_permissions(administrator=True)
    async def viewtickets(interaction: discord.Interaction):
        guild_id = str(interaction.guild.id)
        
        pending_tickets_text = []
        claimed_tickets_text = []
        
        for ticket_id, data in bot.tickets.items():
            if data.get('guild_id') == guild_id and data.get('status') in ['pending', 'claimed']:
                requester = interaction.guild.get_member(data['requester_id'])
                requester_name = requester.display_name if requester else f"未知用戶 (ID: {data['requester_id']})"
                
                ticket_channel_mention = f"<#{data['channel_id']}>" if data.get('channel_id') else "無頻道"
                
                ticket_info = (
                    f"**ID:** `{ticket_id[:8]}`\n"
                    f"**標題:** `{data['title']}`\n"
                    f"**請求者:** {requester_name}\n"
                    f"**頻道:** {ticket_channel_mention}\n"
                )
                
                if data['status'] == 'pending':
                    pending_tickets_text.append(ticket_info + f"**狀態:** 待接手\n")
                elif data['status'] == 'claimed':
                    claimer = interaction.guild.get_member(data['claimed_by'])
                    claimer_name = claimer.display_name if claimer else f"未知管理員 (ID: {data['claimed_by']})"
                    claimed_tickets_text.append(ticket_info + f"**狀態:** 已接手 (由 {claimer_name})\n")
        
        embed = discord.Embed(title="活躍工單列表", color=discord.Color.blue())
        
        if pending_tickets_text:
            embed.add_field(name="待接手工單", value="\n".join(pending_tickets_text), inline=False)
        
        if claimed_tickets_text:
            embed.add_field(name="已接手工單", value="\n".join(claimed_tickets_text), inline=False)
        
        if not pending_tickets_text and not claimed_tickets_text:
            embed.description = "目前沒有活躍工單。"
        
        await interaction.response.send_message(embed=embed)

    # 斜線指令：接手工單
    @bot.tree.command(name="claimticket", description="接手指定工單（管理員專用）")
    @commands.has_permissions(administrator=True)
    async def claimticket(interaction: discord.Interaction, ticket_id: str):
        ticket_data = bot.tickets.get(ticket_id)
        if not ticket_data or ticket_data.get('status') != 'pending':
            await interaction.response.send_message("❌ 此工單已被處理或不存在。", ephemeral=True)
            return

        # 更新工單狀態和處理者
        ticket_data['status'] = 'claimed'
        ticket_data['claimed_by'] = interaction.user.id
        ticket_data['claimed_date'] = datetime.utcnow().isoformat()
        save_data(bot)

        # 更新總覽訊息
        overview_channel = interaction.guild.get_channel(TICKET_OVERVIEW_CHANNEL_ID)
        if overview_channel:
            try:
                message = await overview_channel.fetch_message(ticket_data['overview_message_id'])
                embed = message.embeds[0]
                embed.color = discord.Color.orange()
                if len(embed.fields) > 0:
                    embed.set_field_at(0, name="狀態", value=f"**已接手** (由 {interaction.user.mention} 處理中)", inline=False)
                else:
                    embed.add_field(name="狀態", value=f"**已接手** (由 {interaction.user.mention} 處理中)", inline=False)
                embed.add_field(name="工單頻道", value=f"<#{ticket_data['channel_id']}>", inline=False)
                await message.edit(embed=embed, view=None)
            except Exception as e:
                await interaction.response.send_message(f"❌ 無法更新總覽訊息：{e}", ephemeral=True)
        # 調整工單頻道權限
        ticket_channel = interaction.guild.get_channel(ticket_data['channel_id'])
        if ticket_channel:
            requester_member = ticket_channel.guild.get_member(ticket_data['requester_id'])
            claimer_member = interaction.user

            await ticket_channel.set_permissions(ticket_channel.guild.default_role, read_messages=False)
            if requester_member:
                await ticket_channel.set_permissions(requester_member, read_messages=True, send_messages=True)
            await ticket_channel.set_permissions(claimer_member, read_messages=True, send_messages=True)

            # 通知工單頻道
            ticket_embed = discord.Embed(
                title="✅ 工單已被接手",
                description=f"此工單已由 {claimer_member.mention} 接手處理。\n\n請耐心等待管理員回覆。",
                color=discord.Color.orange()
            )
            ticket_channel_view = TicketChannelView(ticket_id)
            await ticket_channel.send(embed=ticket_embed, view=ticket_channel_view)

            # 通知請求者
            try:
                if requester_member:
                    await requester_member.send(f"你的工單 '{ticket_data['title']}' 已由管理員 {claimer_member.display_name} 接手。請到 {ticket_channel.mention} 頻道查看。")
            except discord.Forbidden:
                print(f"無法私訊用戶 {requester_member.name} (ID: {requester_id}) 關於工單接手資訊。")
        else:
            await interaction.response.send_message("❌ 無法找到工單頻道，請手動確認處理。", ephemeral=True)

        await interaction.response.send_message(f"✅ 已成功接手工單 `{ticket_id}`。", ephemeral=True)

    # 斜線指令：結案工單
    @bot.tree.command(name="close", description="結案指定工單，並刪除工單頻道（管理員專用）")
    @commands.has_permissions(administrator=True)
    async def close(interaction: discord.Interaction, ticket_id: str):
        ticket_data = bot.tickets.get(ticket_id)
        if not ticket_data or ticket_data.get('status') == 'closed':
            await interaction.response.send_message("❌ 此工單已被結案或不存在。", ephemeral=True)
            return

        # 標記工單為已關閉
        ticket_data['status'] = 'closed'
        ticket_data['closed_by'] = interaction.user.id
        ticket_data['closed_date'] = datetime.utcnow().isoformat()
        save_data(bot)

        # 發送結案確認訊息
        await interaction.response.send_message(f"✅ 工單 `{ticket_id}` 已結案。頻道將在 5 秒後刪除。", ephemeral=True)

        # 通知請求者
        requester_id = ticket_data.get('requester_id')
        guild = interaction.guild
        requester_member = guild.get_member(requester_id)
        if requester_member:
            try:
                await requester_member.send(f"你的工單 '{ticket_data['title']}' 已由管理員 {interaction.user.display_name} 結案。感謝你的耐心等待！")
            except discord.Forbidden:
                print(f"無法私訊用戶 {requester_member.name} (ID: {requester_id}) 關於工單結案資訊。")

        # 刪除工單頻道
        ticket_channel = guild.get_channel(ticket_data['channel_id'])
        await asyncio.sleep(5) # 等待 5 秒讓用戶看到確認訊息
        try:
            if ticket_channel:
                await ticket_channel.delete(reason=f"工單已結案 (由 {interaction.user.display_name} 結案)")
        except discord.Forbidden:
            await interaction.followup.send(f"❌ 無法刪除工單頻道。請手動刪除此頻道: {ticket_channel.mention}")

    # 斜線指令：顯示所有可用指令與說明
    # @bot.tree.command(name="showcommands", description="顯示所有可用指令與說明")
    # async def showcommands(interaction: discord.Interaction):
    #     help_text = """
    #     **📖 芳華園社群管理 Bot 指令列表：**

    #     **🌟 成員指令：**
    #     `$kd warnings [選填 @成員]`：查詢你或指定成員的警告紀錄。
    #     `$kd newticket <標題>`：開立新的工單，管理員會收到通知並處理。

    #     **🛡️ 管理員指令 (需要相應權限)：**
    #     `$kd warn @成員 <理由>`：對指定成員發出警告，若警告次數達標將自動處理。
    #     `$kd removewarn @成員 <編號|all>`：移除指定成員的單次警告（提供編號）或所有警告（輸入 `all`）。
    #     `$kd timeout @成員 <分鐘數> [理由]`：將成員禁言指定時間（分鐘）。
    #     `$kd kick @成員 [理由]`：將成員從伺服器中踢出。
    #     `$kd viewtickets`：查看所有活躍工單的列表。
    #     `$kd claimticket <工單ID>`：可接手工單，工單將轉為已接手狀態。
    #     `$kd close <工單ID>`：結案指定工單，並刪除工單頻道。
    #     `$kd rules`：在預設的群規頻道發布最新的社群規範。

    #     **💡 小提示：**
    #     * `[選填]` 表示該參數是可選的。
    #     * `<參數>` 表示該參數是必須的。
    #     * `<編號|all>` 表示你可以輸入數字或 `all`。
    #     * 如果指令中包含空格的理由，請在理由前加上 `*`，例如：`$kd warn @user *這個是一個很長的理由`
    #     """
    #     await interaction.response.send_message(help_text)

    @bot.event
    async def on_guild_channel_delete(channel):
        # 檢查是否為工單頻道
        for ticket_id, ticket_data in bot.tickets.items():
            if ticket_data.get('channel_id') == channel.id and ticket_data.get('status') != 'closed':
                ticket_data['status'] = 'closed'
                ticket_data['closed_by'] = 'channel_deleted'
                ticket_data['closed_date'] = datetime.utcnow().isoformat()
                save_data(bot)
                print(f"工單 {ticket_id} 已因頻道刪除自動結案。")
                break

    @bot.event
    async def on_ready():
        await bot.wait_until_ready()

        try:
            bot.tree.clear_commands(guild=None)  # 清空全域指令
            synced = await bot.tree.sync()
            print(f"✅ 強制同步 {len(synced)} 個指令：")
            for cmd in synced:
                print(f"🔹 /{cmd.name}")
        except Exception as e:
            print(f"❌ 同步失敗：{e}")
            
    class SetupBotRulesModal(discord.ui.Modal, title="自訂群規內容"):
        rules_content = discord.ui.TextInput(
            label="群規內容",
            style=discord.TextStyle.paragraph,
            placeholder="請輸入自訂群規內容（可複製貼上）",
            required=True,
            max_length=2000
        )

        def __init__(self, callback):
            super().__init__()
            self._callback = callback

        async def on_submit(self, interaction: discord.Interaction):
            await self._callback(interaction, self.rules_content.value)


    class SetupBotCategoryModal(discord.ui.Modal, title="填入工單類別ID"):
        category_id = discord.ui.TextInput(
            label="工單類別ID",
            placeholder="請輸入工單類別ID（如 123456789012345678）",
            required=True,
            max_length=30
        )

        def __init__(self, callback):
            super().__init__()
            self._callback = callback

        async def on_submit(self, interaction: discord.Interaction):
            await self._callback(interaction, self.category_id.value)


    class SetupBotChannelModal(discord.ui.Modal, title="選擇頻道ID"):
        channel_id = discord.ui.TextInput(
            label="頻道ID",
            placeholder="請輸入頻道ID（如 123456789012345678）",
            required=True,
            max_length=30
        )
        def __init__(self, label, callback):
            super().__init__()
            self._callback = callback
            self.title = label

        async def on_submit(self, interaction: discord.Interaction):
            await self._callback(interaction, self.channel_id.value)


    class SetupBotView(discord.ui.View):
        def __init__(self, guild, callback):
            super().__init__(timeout=300)
            self.guild = guild
            self.callback = callback
            self.ticket_category_id = None
            self.ticket_overview_channel_id = None
            self.rules_channel_id = None
            self.role_button_channel_id = None
            self.rules_mode = None
            self.rules_content = None
            self.admin_role_id = None

            # 頻道選擇下拉式選單（合併為一個選單，依序選三個頻道）
            channel_options = [
                discord.SelectOption(label=ch.name, value=str(ch.id))
                for ch in guild.text_channels
            ]
            self.channel_multi_select = discord.ui.Select(
                placeholder="依序選擇：工單總覽頻道, 群規頻道, 身分組按鈕訊息頻道",
                options=channel_options,
                min_values=3,
                max_values=3
            )
            self.channel_multi_select.callback = self.channel_multi_selected
            self.add_item(self.channel_multi_select)

            # 工單類別ID輸入
            self.category_button = discord.ui.Button(label="填入工單類別ID", style=discord.ButtonStyle.primary)
            self.category_button.callback = self.category_input
            self.add_item(self.category_button)

            # 群規內容方式選擇
            self.rules_mode_select = discord.ui.Select(
                placeholder="選擇群規內容方式",
                options=[
                    discord.SelectOption(label="使用預設群規", value="default"),
                    discord.SelectOption(label="自訂群規內容", value="custom")
                ],
                min_values=1,
                max_values=1
            )
            self.rules_mode_select.callback = self.rules_mode_selected
            self.add_item(self.rules_mode_select)

            # 管理員身分組選擇
            role_options = [
                discord.SelectOption(label=role.name, value=str(role.id))
                for role in guild.roles if not role.is_default()
            ]
            self.admin_role_select = discord.ui.Select(
                placeholder="選擇工單管理員身分組（能處理工單）",
                options=role_options,
                min_values=1,
                max_values=1
            )
            self.admin_role_select.callback = self.admin_role_selected
            self.add_item(self.admin_role_select)

            # 完成按鈕
            self.confirm_button = discord.ui.Button(label="完成設定", style=discord.ButtonStyle.success)
            self.confirm_button.callback = self.confirm
            self.add_item(self.confirm_button)

        async def channel_multi_selected(self, interaction: discord.Interaction):
            # 順序：工單總覽頻道, 群規頻道, 身分組按鈕訊息頻道
            self.ticket_overview_channel_id = int(self.channel_multi_select.values[0])
            self.rules_channel_id = int(self.channel_multi_select.values[1])
            self.role_button_channel_id = int(self.channel_multi_select.values[2])
            await interaction.response.send_message(
                f"已選擇工單總覽頻道：<#{self.ticket_overview_channel_id}>\n"
                f"已選擇群規頻道：<#{self.rules_channel_id}>\n"
                f"已選擇身分組按鈕訊息頻道：<#{self.role_button_channel_id}>", ephemeral=True
            )

        async def category_input(self, interaction: discord.Interaction):
            await interaction.response.send_modal(SetupBotCategoryModal(self.category_callback))

        async def category_callback(self, interaction: discord.Interaction, value):
            self.ticket_category_id = value.strip()
            await interaction.response.send_message(f"已填入工單類別ID：`{self.ticket_category_id}`", ephemeral=True)

        async def rules_mode_selected(self, interaction: discord.Interaction):
            self.rules_mode = self.rules_mode_select.values[0]
            if self.rules_mode == "custom":
                await interaction.response.send_modal(SetupBotRulesModal(self.custom_rules_callback))
            else:
                self.rules_content = RULES_CONTENT_PT1
                await interaction.response.send_message("已選擇預設群規內容。", ephemeral=True)

        async def custom_rules_callback(self, interaction: discord.Interaction, content):
            self.rules_content = content
            await interaction.response.send_message("已輸入自訂群規內容。", ephemeral=True)

        async def admin_role_selected(self, interaction: discord.Interaction):
            self.admin_role_id = int(self.admin_role_select.values[0])
            await interaction.response.send_message(f"已選擇工單管理員身分組：<@&{self.admin_role_id}>", ephemeral=True)

        async def confirm(self, interaction: discord.Interaction):
            if not self.ticket_category_id or not self.ticket_overview_channel_id or not self.rules_channel_id or not self.role_button_channel_id or not self.rules_content or not self.admin_role_id:
                await interaction.response.send_message("請先填入所有項目並完成設定。", ephemeral=True)
                return
            bot.setup_config = {
                "ticket_category_id": int(self.ticket_category_id),
                "ticket_overview_channel_id": int(self.ticket_overview_channel_id),
                "rules_channel_id": int(self.rules_channel_id),
                "role_button_channel_id": int(self.role_button_channel_id),
                "rules_content": self.rules_content,
                "admin_role_id": int(self.admin_role_id)
            }
            embed1 = discord.Embed(
                title="✅ 機器人伺服器設定結果",
                description=(
                    f"**工單類別ID**: `{self.ticket_category_id}`\n"
                    f"**工單總覽頻道ID**: `<#{self.ticket_overview_channel_id}>`\n"
                    f"**群規頻道ID**: `<#{self.rules_channel_id}>`\n"
                    f"**身分組按鈕訊息頻道ID**: `<#{self.role_button_channel_id}>`\n"
                    f"**管理員身分組ID**: <@&{self.admin_role_id}>"
                ),
                color=discord.Color.green()
            )
            embed2 = discord.Embed(
                title="群規內容",
                description=f"{self.rules_content[:1500]}{'...' if len(self.rules_content) > 1500 else ''}",
                color=discord.Color.blue()
            )
            await interaction.response.send_message(embed=embed1, ephemeral=True)
            await interaction.followup.send(embed=embed2, ephemeral=True)
            self.stop()

    @bot.tree.command(name="setupbot", description="下拉選單設定伺服器（管理員專用）")
    @app_commands.checks.has_permissions(administrator=True)
    async def setupbot(interaction: discord.Interaction):
        view = SetupBotView(interaction.guild, None)
        await interaction.response.send_message(
            "請依序選擇工單總覽頻道、群規頻道、身分組頻道（一次選三個）、工單類別ID、群規內容方式、管理員身分組，並點擊「完成設定」。",
            view=view,
            ephemeral=True
        )

    class RoleButtonView(View):
        def __init__(self, role_id):
            super().__init__(timeout=None)
            self.role_id = role_id

        @discord.ui.button(label="領取身分組", style=discord.ButtonStyle.primary, custom_id="get_role")
        async def get_role(self, interaction: discord.Interaction, button: Button):
            role = interaction.guild.get_role(self.role_id)
            if not role:
                await interaction.response.send_message("❌ 找不到指定身分組。", ephemeral=True)
                return
            if role in interaction.user.roles:
                await interaction.response.send_message("你已經擁有此身分組！", ephemeral=True)
                return
            try:
                await interaction.user.add_roles(role, reason="使用按鈕領取身分組")
                await interaction.response.send_message(f"✅ 已成功領取 {role.mention} 身分組！", ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(f"❌ 領取失敗: {e}", ephemeral=True)

    class MultiRoleButtonView(View):
        def __init__(self, roles, button_texts=None):
            super().__init__(timeout=None)
            self.roles = roles
            self.button_texts = button_texts or [role.name for role in roles]
            for idx, role in enumerate(roles):
                self.add_item(self.make_button(role.id, self.button_texts[idx]))

        def make_button(self, role_id, label):
            button = Button(label=label, style=discord.ButtonStyle.primary, custom_id=f"role_{role_id}")
            async def callback(interaction: discord.Interaction):
                role = interaction.guild.get_role(role_id)
                if not role:
                    await interaction.response.send_message("❌ 找不到指定身分組。", ephemeral=True)
                    return
                if role in interaction.user.roles:
                    try:
                        await interaction.user.remove_roles(role, reason="使用按鈕移除身分組")
                        await interaction.response.send_message(f"✅ 已移除 {role.mention} 身分組！", ephemeral=True)
                    except Exception as e:
                        await interaction.response.send_message(f"❌ 移除失敗: {e}", ephemeral=True)
                else:
                    try:
                        await interaction.user.add_roles(role, reason="使用按鈕領取身分組")
                        await interaction.response.send_message(f"✅ 已成功領取 {role.mention} 身分組！", ephemeral=True)
                    except Exception as e:
                        await interaction.response.send_message(f"❌ 領取失敗: {e}", ephemeral=True)
            button.callback = callback
            return button

    @bot.tree.command(
        name="rolebutton",
        description="在指定頻道發送多個領取/移除身分組按鈕訊息（管理員專用）"
    )
    @app_commands.checks.has_permissions(administrator=True)  # ✅ 用 app_commands 的
    async def rolebutton(
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        roles: str,
        message: str = "點擊下方按鈕領取/移除身分組！",
        button_texts: str = ""
    ):
        role_objs = []
        for rid in roles.split(","):
            rid = rid.strip()
            if rid.startswith("<@&") and rid.endswith(">"):
                rid = rid[3:-1]
            role = interaction.guild.get_role(int(rid))
            if role:
                role_objs.append(role)
        
        if not role_objs:
            await interaction.response.send_message("❌ 沒有有效的身分組。", ephemeral=True)
            return
        
        btn_texts = [t.strip() for t in button_texts.split(",")] if button_texts else [role.name for role in role_objs]
        view = MultiRoleButtonView(role_objs, btn_texts)

        embed = discord.Embed(
            title="領取/移除身分組",
            description=message,
            color=discord.Color.green()
        )
        await channel.send(embed=embed, view=view)
        await interaction.response.send_message(f"✅ 已在 {channel.mention} 發送領取/移除身分組的按鈕訊息。", ephemeral=True)

    @bot.tree.command(name="post_rules", description="在公告頻道發送群規")
    async def post_rules(interaction: discord.Interaction, channel: discord.TextChannel):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ 你沒有權限使用此指令。", ephemeral=True)
            return

        embed = discord.Embed(title="📜 群規", description=RULES_CONTENT_PT1, color=discord.Color.blue())
        await channel.send(embed=embed)
        embed2 = discord.Embed(title="📜 群規", description=RULES_CONTENT_PT2, color=discord.Color.blue())
        await channel.send(embed=embed2)
        await interaction.response.send_message(f"✅ 群規已發送到 {channel.mention}", ephemeral=True)


    @bot.tree.command(name="rules", description="查看群規")
    async def rules(interaction: discord.Interaction):
        embed = discord.Embed(title="📜 群規", description=RULES_CONTENT_PT1, color=discord.Color.blue())
        await interaction.user.send(embed=embed)
        embed2 = discord.Embed(title="📜 群規", description=RULES_CONTENT_PT2, color=discord.Color.blue())
        await interaction.user.send(embed=embed2)
        