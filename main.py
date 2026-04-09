import os, sys
import io
import certifi
os.environ["SSL_CERT_FILE"] = certifi.where()
import discord
from discord.ext import commands, tasks
import aiosqlite
import json
import re
import time
import asyncio
import datetime
import aiohttp
from dotenv import load_dotenv

if getattr(sys, 'frozen', False):
    sys.path.append(os.path.dirname(sys.executable))

# ==========================================
# 0. Core Configuration
# ==========================================
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

# 从 .env 安全加载多 ID 列表
def get_id_list(env_key):
    val = os.getenv(env_key, "")
    return [int(x.strip()) for x in val.split(",") if x.strip().isdigit()]

OWNER_IDS = get_id_list("OWNER_IDS")
AUTHORIZED_ADMINS = get_id_list("AUTHORIZED_ADMINS")
QRIS_ADMIN_A = int(os.getenv("QRIS_ADMIN_A", 0))
QRIS_ADMIN_B = int(os.getenv("QRIS_ADMIN_B", 0))

SCRIPT_TICKET_OPEN_TEXT = os.getenv("SCRIPT_TICKET_OPEN_TEXT", "New Script Ticket")
SUPPORT_TICKET_OPEN_TEXT = os.getenv("SUPPORT_TICKET_OPEN_TEXT", "New Support Ticket")

CHANNEL_CONFIG = {
    "STATUS_BOARD": int(os.getenv("STATUS_BOARD", 0)), 
    "VERIFY_PANEL": int(os.getenv("VERIFY_PANEL", 0)), 
    "BOT_DASHBOARD": int(os.getenv("BOT_DASHBOARD", 0)),
    "REPS_CHANNEL": int(os.getenv("REPS_CHANNEL", 0))
}
ROLE_CONFIG = { "VERIFY_ROLE": int(os.getenv("VERIFY_ROLE", 0)) }

# ==========================================
# 全局工具函数
# ==========================================
cooldowns = {}
def check_cooldown(user_id, seconds=3):
    now = time.time()
    if user_id in cooldowns and now - cooldowns[user_id] < seconds:
        return False, int(seconds - (now - cooldowns[user_id]))
    cooldowns[user_id] = now
    return True, 0

db_conn = None 

async def setup_db():
    global db_conn
    db_conn = await aiosqlite.connect("shop.db")
    db_conn.row_factory = aiosqlite.Row 
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS users (discord_id TEXT PRIMARY KEY, balance REAL DEFAULT 0)''')
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS game_names (in_game_name TEXT PRIMARY KEY COLLATE NOCASE, discord_id TEXT)''')
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS products (code TEXT PRIMARY KEY, name TEXT, price REAL, stock TEXT DEFAULT '[]', sold INTEGER DEFAULT 0)''')
    try: await db_conn.execute('''ALTER TABLE products ADD COLUMN type TEXT DEFAULT 'acc' ''')
    except: pass 
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)''')
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS history (discord_id TEXT, item_name TEXT, quantity INTEGER, accounts TEXT, timestamp INTEGER)''')
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS processed_webhooks (msg_id TEXT PRIMARY KEY)''')
    await db_conn.execute('''CREATE TABLE IF NOT EXISTS admin_balances (discord_id TEXT PRIMARY KEY, balance REAL DEFAULT 0)''')
    try: await db_conn.execute('''ALTER TABLE products ADD COLUMN custom_msg TEXT DEFAULT '' ''')
    except: pass
    
    default_settings = {
        'webhook_log_channel': os.getenv('WEBHOOK_LOG_CHANNEL', ''),
        'restock_channel': os.getenv('RESTOCK_CHANNEL', ''),
        'allowed_webhook': os.getenv('ALLOWED_WEBHOOK', ''),
        'announcement_channel': os.getenv('ANNOUNCEMENT_CHANNEL', ''),
        'usdt_trc20': os.getenv('USDT_TRC20', ''),
        'usdt_erc20': os.getenv('USDT_ERC20', ''),
        'usdt_bep20': os.getenv('USDT_BEP20', ''),
        'depo_world': 'NOT_SET',
        'depo_owner': 'NOT_SET'
    }
    for k, v in default_settings.items():
        await db_conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    await db_conn.commit()

async def query_db(query, args=(), one=False):
    global db_conn
    if db_conn is None: return None
    cur = await db_conn.execute(query, args)
    if query.strip().upper().startswith("SELECT"):
        rv = await cur.fetchall()
        return (rv[0] if rv else None) if one else rv
    else:
        await db_conn.commit()
        return None

async def get_setting(key, default=""):
    row = await query_db("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return row["value"] if row else default

# ==========================================
# Player Checker
# ==========================================
class PlayerChecker(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.status_message = None
        self.update_status.start()

    def cog_unload(self):
        self.update_status.cancel()

    @tasks.loop(seconds=15)
    async def update_status(self):
        players_url = "https://bvaaweb.vercel.app/api/players" 
        mods_url = "https://bvaaweb.vercel.app/api/mods"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(players_url) as resp_players:
                    if resp_players.status == 200: players_data = await resp_players.json()
                    else: return
                async with session.get(mods_url) as resp_mods:
                    if resp_mods.status == 200: mods_data = await resp_mods.json()
                    else: return
        except Exception: return

        players = players_data.get("count", 0)
        change = players_data.get("change", 0)
        diff_str = f"+{change}" if change >= 0 else str(change)
        
        online_mods = mods_data.get("online", [])
        undercover_mods = mods_data.get("undercover", [])
        mods_list = [f" {mod.get('name')}" for mod in online_mods]
        mods_list.extend([f"<a:ONLINEMOD:1485141048090034176> {mod.get('name')}-undercover" for mod in undercover_mods])
        mods_text = "\n".join(mods_list) if mods_list else "🔴 No Mods Online"
        
        embed = discord.Embed(title="Player | Moderator - Checker", color=discord.Color.dark_theme(), timestamp=datetime.datetime.now())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif?ex=69c0c310&is=69bf7190&hm=2c3b44099b3cc94e3f6319e281797dddd584245ea23730729bfdb3660c4aa4cc&=&width=640&height=360")
        embed.add_field(name="<:Bot:1482724091390595162> Player Count 📊", value=f"╰➤ **{players:,}** (  {diff_str} Player)", inline=False)
        embed.add_field(name="Mods Online", value=mods_text, inline=False)
        embed.add_field(name="Last Player Check", value=f"╰➤ <t:{int(time.time())}:R>", inline=False)
        embed.set_footer(text="Player Checker By Misa T-T")

        channel = self.bot.get_channel(CHANNEL_CONFIG["STATUS_BOARD"])
        if not channel: return

        if self.status_message:
            try: await self.status_message.edit(embed=embed)
            except discord.NotFound: self.status_message = await channel.send(embed=embed)
        else:
            await channel.purge(limit=5) 
            self.status_message = await channel.send(embed=embed)

    @update_status.before_loop
    async def before_update_status(self):
        await self.bot.wait_until_ready()

# ==========================================
# 机器人主类
# ==========================================
class GrowBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.remove_command('help')
        self.buy_lock = asyncio.Lock()
        
        # 将配置挂载到 bot 上，方便 Cog 调用
        self.OWNER_IDS = OWNER_IDS
        self.AUTHORIZED_ADMINS = AUTHORIZED_ADMINS
        self.CHANNEL_CONFIG = CHANNEL_CONFIG
        self.ROLE_CONFIG = ROLE_CONFIG
        self.QRIS_ADMIN_A = QRIS_ADMIN_A
        self.QRIS_ADMIN_B = QRIS_ADMIN_B
        self.SCRIPT_TICKET_OPEN_TEXT = SCRIPT_TICKET_OPEN_TEXT
        self.SUPPORT_TICKET_OPEN_TEXT = SUPPORT_TICKET_OPEN_TEXT
        
        self.query_db = query_db
        self.get_setting = get_setting
        self.check_cooldown = check_cooldown

    async def setup_hook(self):
        await setup_db()
        await self.add_cog(PlayerChecker(self))
        
        # 加载所有分离出的模块
        modules = ['gacha', 'music', 'license', 'cogs.admin', 'cogs.tickets', 'cogs.store']
        for mod in modules:
            try:
                await self.load_extension(mod)
                print(f"📦 Loaded Module: {mod}")
            except Exception as e:
                print(f"⚠️ Failed to load {mod}: {e}")

bot = GrowBot()
bot_statuses = {} 
bot_dashboard_msg = None 

@bot.event
async def on_close():
    global db_conn
    if db_conn:
        print("💾 Closing DB Connection...")
        await db_conn.close()

@bot.event
async def on_ready():
    print(f"✅ Bot is ready and logged in as: {bot.user}")
    store_sys = bot.get_cog("StoreSystem")
    if store_sys: await store_sys.refresh_all_stores()

@bot.event
async def on_message(msg):
    global bot_dashboard_msg 
    if msg.author.bot and not msg.webhook_id: return

    restock_ch = await get_setting('restock_channel')
    log_ch = await get_setting('webhook_log_channel')
    allowed_wh = await get_setting('allowed_webhook')
    ann_ch = await get_setting('announcement_channel')

    # 处理补货
    if str(msg.channel.id) == restock_ch and msg.attachments:
        file = msg.attachments[0]
        if file.filename.endswith(".txt"):
            categories = await query_db("SELECT * FROM products")
            target = None
            normalized_fname = re.sub(r'[^A-Z0-9]', '', file.filename.upper())
            for cat in categories:
                normalized_cat_name = re.sub(r'[^A-Z0-9]', '', cat["name"].upper())
                if normalized_cat_name in normalized_fname: target = cat; break
                if cat["code"].upper() in normalized_fname: target = cat; break
                core_match = re.search(r'LV\s*(\d+)', cat["name"].upper())
                if core_match and f"LV{core_match.group(1)}" in normalized_fname: target = cat; break

            if target:
                raw = await file.read()
                new_accs = [l.strip() for l in raw.decode('utf-8').splitlines() if l.strip() and "Your Product" not in l]
                if new_accs:
                    cd = target["code"]
                    old_stock = json.loads(target["stock"] if target["stock"] else "[]")
                    new_stock_list = old_stock + new_accs
                    await query_db("UPDATE products SET stock = ? WHERE code = ?", (json.dumps(new_stock_list), cd))
                    store_sys = bot.get_cog("StoreSystem")
                    if store_sys: await store_sys.refresh_all_stores()
                    try:
                        ann_channel = bot.get_channel(int(ann_ch))
                        if ann_channel: await ann_channel.send(f"🎉 **RESTOCK ALERT** 🎉\n**{target['name']}** just restocked `{len(new_accs)}` items! Head over to the store to get them! @everyone")
                    except Exception as e: print(f"Announcement failed: {e}")
                    return await msg.reply(f"✅ **Restock Successful!**\nCategory: `{target['name']}`\nImported: `{len(new_accs)}` items.\nTotal Stock: `{len(new_stock_list)}`")
            else: return await msg.reply(f"⚠️ Failed to match a category for file `{file.filename}`.")

    await bot.process_commands(msg)
    
    # Webhook 充值与机器人状态
    if str(msg.channel.id) == log_ch and str(msg.webhook_id) == allowed_wh:
        already_processed = await query_db("SELECT msg_id FROM processed_webhooks WHERE msg_id = ?", (str(msg.id),), one=True)
        if already_processed: return 

        if msg.embeds:
            d = msg.embeds[0].description or ""
            m = re.search(r"GrowID:\s*([a-zA-Z0-9_]+).*?Amount:\s*(\d+)\s*(WorldLock|DiamondLock|BlueGemLock)", d, re.DOTALL)
            if m:
                gid, amt, curr = m.group(1), int(m.group(2)), m.group(3)
                if curr == "WorldLock": val = amt
                elif curr == "DiamondLock": val = amt * 100
                else: val = amt * 10000
                
                u = await query_db("SELECT discord_id FROM game_names WHERE in_game_name = ?", (gid,), one=True)
                if u:
                    await query_db("UPDATE users SET balance = balance + ? WHERE discord_id = ?", (val, u["discord_id"]))
                    await query_db("INSERT INTO processed_webhooks (msg_id) VALUES (?)", (str(msg.id),))
                    await msg.reply(f"✅ Auto Top-up successful for GrowID: `{gid}` (+{val} WL)")
                    
                    coins_to_add = int(val // 1000) 
                    if coins_to_add > 0:
                        await query_db("INSERT OR IGNORE INTO gacha_users (discord_id) VALUES (?)", (u["discord_id"],))
                        await query_db("UPDATE gacha_users SET coins = coins + ? WHERE discord_id = ?", (coins_to_add, u["discord_id"]))
                        await msg.channel.send(f"🎰 <@{u['discord_id']}> You also received **{coins_to_add} Gacha Coin(s)**! Enjoy!")
        
        if "BOT ONLINE ALERT" in d or "BOT OFFLINE ALERT" in d:
            name_match = re.search(r"Bot Name:\s*([a-zA-Z0-9_]+)", d)
            world_match = re.search(r"World:\s*([a-zA-Z0-9_]+)", d)
            if name_match and world_match:
                bot_name = name_match.group(1)
                world_name = world_match.group(1)
                is_online = "BOT ONLINE ALERT" in d
                
                bot_statuses[bot_name] = {
                    "world": world_name,
                    "status": "<a:ONLINEMOD:1485141048090034176> **ONLINE**" if is_online else "🔴 **OFFLINE**",
                    "timestamp": int(time.time())
                }
                embed = discord.Embed(title="REAL-TIME BOT DASHBOARD", description="Live monitoring of all registered bots.", color=discord.Color.dark_theme(), timestamp=datetime.datetime.now())
                embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif?ex=69c0c310&is=69bf7190&hm=2c3b44099b3cc94e3f6319e281797dddd584245ea23730729bfdb3660c4aa4cc&=&width=640&height=360")
                for b_name, b_info in bot_statuses.items():
                    embed.add_field(name=f"╰➤ {b_name}", value=f"**World:** `{b_info['world']}`\n**Status:** {b_info['status']}\n**Updated:** <t:{b_info['timestamp']}:R>", inline=True)
                embed.set_footer(text="Bot Status Tracker")
                
                target_channel = bot.get_channel(CHANNEL_CONFIG["BOT_DASHBOARD"])
                if not target_channel: return
                
                if bot_dashboard_msg:
                    try: await bot_dashboard_msg.edit(embed=embed)
                    except discord.NotFound: bot_dashboard_msg = await target_channel.send(embed=embed)
                else:
                    await target_channel.purge(limit=10) 
                    bot_dashboard_msg = await target_channel.send(embed=embed)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound): return
    if isinstance(error, commands.MissingPermissions):
        return await ctx.send(f"❌ 你没有权限执行此指令！需要: `{error.missing_permissions}`", delete_after=5)
    print(f"🔥 [错误报告] 指令 '{ctx.command}' 运行出错: {error}")

if __name__ == "__main__":
    if not BOT_TOKEN: print("❌ ERROR: BOT_TOKEN is missing!")
    else: bot.run(BOT_TOKEN)