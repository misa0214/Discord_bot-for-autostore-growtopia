import discord
from discord.ext import commands
import random
import string
import aiohttp
import asyncio
import time
import json
import io
import os
import datetime

# ==========================================
# 核心修复：直接把 main.py 里的菜单类搬过来，防止循环导入
# ==========================================
class FunctionSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Set User", description="Set your username first before Depo", emoji="📝", value="set_user"),
            discord.SelectOption(label="Deposit", description="Know the Deposit Details", emoji="<a:yellowearth:1482726266896515274>", value="deposit"),
            discord.SelectOption(label="Balance", description="Show your account balance", emoji="📊", value="balance"),
            discord.SelectOption(label="My Orders", description="Show Ur Purchase History", emoji="📜", value="my_orders"),
            discord.SelectOption(label="USDT", description="Purchase Using USDT", emoji="💳", value="usdt")
        ]
        super().__init__(placeholder="🔎 Selected Menu...", min_values=1, max_values=1, options=options, custom_id="func_select_lic")

    async def callback(self, itr: discord.Interaction):
        # 这里的逻辑和 main.py 保持一致
        val = self.values[0]
        uid = str(itr.user.id)

        if val == "set_user":
            modal = discord.ui.Modal(title="📝 Link GrowID")
            modal.add_item(discord.ui.TextInput(label="GrowID", placeholder="Enter your in-game name", required=True))
            async def on_modal_submit(interaction):
                gname = modal.children[0].value
                await self.view.cog.bot.query_db("INSERT OR IGNORE INTO users (discord_id, balance) VALUES (?, 0)", (uid,))
                await self.view.cog.bot.query_db("REPLACE INTO game_names (in_game_name, discord_id) VALUES (?, ?)", (gname, uid))
                await interaction.response.send_message(f"✅ Successfully linked! GrowID: `{gname}`", ephemeral=True)
            modal.on_submit = on_modal_submit
            await itr.response.send_modal(modal)

        elif val == "balance":
            u = await self.view.cog.bot.query_db("SELECT balance FROM users WHERE discord_id = ?", (uid,), one=True)
            balance = u['balance'] if u else 0
            await itr.response.send_message(f"💰 Balance: **{balance} WL**", ephemeral=True)
            
        elif val == "my_orders":
            history = await self.view.cog.bot.query_db("SELECT * FROM history WHERE discord_id = ? ORDER BY timestamp DESC", (uid,))
            if not history: return await itr.response.send_message("❌ No purchase history.", ephemeral=True)
            content = "=== 🛒 PURCHASE HISTORY ===\n\n"
            for row in history:
                buy_time = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(row['timestamp'] + 8*3600))
                content += f"🕒 Date: {buy_time}\n🎁 Item: {row['item_name']}\n🔑 Details: {row['accounts']}\n" + "-"*30 + "\n"
            file_bytes = io.BytesIO(content.encode('utf-8'))
            await itr.response.send_message("📜 Sent to DMs!", ephemeral=True)
            await itr.user.send(file=discord.File(fp=file_bytes, filename=f"history_{uid}.txt"))
        
        # 其他选项可根据需要添加，或提示玩家使用主商店

# ==========================================
# UI: 下拉菜单
# ==========================================
class ScriptSelect(discord.ui.Select):
    def __init__(self, products, cog):
        self.cog = cog
        options = []
        for p in products:
            price_display = int(p['price']) if p['price'].is_integer() else p['price']
            options.append(discord.SelectOption(
                label=p['name'],
                description=f"Price: {price_display} WL | Self-Setup",
                value=p['code'],
                emoji="📜"
            ))
            
        if not options:
            options.append(discord.SelectOption(label="Out of Stock", description="Check back later!", value="none"))
            super().__init__(placeholder="🛒 No scripts available...", min_values=1, max_values=1, options=options, disabled=True, custom_id="script_select_empty")
        else:
            super().__init__(placeholder="🛒 Select a script to purchase...", min_values=1, max_values=1, options=options, custom_id="script_select")

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none": return
        uid = str(interaction.user.id)
        code = self.values[0].upper()
        
        await interaction.response.defer(ephemeral=True)

        async with self.cog.bot.buy_lock:
            p = await self.cog.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
            if not p: return await interaction.followup.send("❌ Product not found.", ephemeral=True)
            
            user = await self.cog.bot.query_db("SELECT balance FROM users WHERE discord_id = ?", (uid,), one=True)
            if not user or user["balance"] < p["price"]:
                return await interaction.followup.send(f"❌ Insufficient balance. Need **{p['price']} WL**.", ephemeral=True)
            
            new_key = self.cog.generate_key()
            success = await self.cog.register_key_to_google(new_key, uid)
            
            if not success:
                return await interaction.followup.send("❌ API Error! Failed to sync key.", ephemeral=True)

            # 发送本地原始文件
            file_path = "autousewhen100.lua"
            if not os.path.exists(file_path):
                return await interaction.followup.send(f"❌ Error: `{file_path}` not found.", ephemeral=True)

            try:
                embed = discord.Embed(title="✅ Purchase Successful", color=discord.Color.green())
                embed.add_field(name="📦 Script", value=f"**{p['name']}**", inline=False)
                embed.add_field(name="🔑 Your Key", value=f"```\n{new_key}\n```", inline=False)
                await interaction.user.send(embed=embed, file=discord.File(file_path))
            except discord.Forbidden:
                return await interaction.followup.send("❌ Please enable DMs!", ephemeral=True)

            await self.cog.bot.query_db("UPDATE users SET balance = balance - ? WHERE discord_id = ?", (p["price"], uid))
            await self.cog.bot.query_db("UPDATE products SET sold = sold + 1 WHERE code = ?", (code,))
            await self.cog.bot.query_db("INSERT INTO history (discord_id, item_name, quantity, accounts, timestamp) VALUES (?, ?, ?, ?, ?)", 
                           (uid, p['name'], 1, f"Key: {new_key}", int(time.time())))

            await self.cog.refresh_script_stores()
            await interaction.followup.send(f"✅ Check DMs for your script and key!", ephemeral=True)

class ScriptStoreView(discord.ui.View):
    def __init__(self, products, cog):
        super().__init__(timeout=None)
        self.cog = cog
        self.add_item(FunctionSelect()) # 使用本文件定义的 FunctionSelect
        self.add_item(ScriptSelect(products, cog))

class LicenseSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.gas_url = "https://script.google.com/macros/s/AKfycbzSevQF3-2d0PcdFd7Fz_sDJHIWAjcxhN0uFOkkNgjuPQqDJkuyDykaLTNt9ZHwIHYs/exec"

    def generate_key(self):
        return ''.join(random.choices(string.ascii_letters + string.digits, k=24))

    async def register_key_to_google(self, key, discord_id):
        async with aiohttp.ClientSession() as session:
            payload = {"action": "add_key", "key": key, "buyer_id": str(discord_id)}
            try:
                async with session.post(self.gas_url, data=payload) as resp:
                    return "SUCCESS" in await resp.text()
            except: return False

    async def get_script_components(self):
        embed = discord.Embed(title="📜 PREMIUM SCRIPT STORE 📜", color=discord.Color.purple(), timestamp=datetime.datetime.now())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        products = await self.bot.query_db("SELECT * FROM products WHERE type = 'script'")
        return embed, ScriptStoreView(products or [], self)

    async def refresh_script_stores(self):
        c_id = await self.bot.query_db("SELECT value FROM settings WHERE key='script_channel_id'", one=True)
        m_id = await self.bot.query_db("SELECT value FROM settings WHERE key='script_message_id'", one=True)
        if c_id and m_id:
            try:
                channel = self.bot.get_channel(int(c_id["value"])) or await self.bot.fetch_channel(int(c_id["value"]))
                msg = await channel.fetch_message(int(m_id["value"]))
                embed, view = await self.get_script_components()
                await msg.edit(embed=embed, view=view)
            except: pass

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def addscript(self, ctx, code: str, name: str, price: float):
        await self.bot.query_db("REPLACE INTO products (code, name, price, stock, type) VALUES (?, ?, ?, '[]', 'script')", (code.upper(), name, price))
        await self.refresh_script_stores()
        await ctx.send(f"✅ Script `{name}` added.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def scriptstore(self, ctx):
        try: await ctx.message.delete()
        except: pass
        embed, view = await self.get_script_components()
        msg = await ctx.send(embed=embed, view=view)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('script_channel_id', ?)", (str(msg.channel.id),))
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('script_message_id', ?)", (str(msg.id),))

async def setup(bot):
    await bot.add_cog(LicenseSystem(bot))