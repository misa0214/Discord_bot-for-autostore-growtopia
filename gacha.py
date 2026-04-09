import discord
from discord.ext import commands
import random
import time
import asyncio

# 🎮 Gacha Terminal UI View
class GachaView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    # 🔴 Button 1: ROLL GACHA
    @discord.ui.button(label="🎰 ROLL (1 COIN)", style=discord.ButtonStyle.success, custom_id="gacha_roll_btn")
    async def roll_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        
        # 1. Lock & Deduct Coin
        async with self.bot.buy_lock:
            user = await self.bot.query_db("SELECT coins FROM gacha_users WHERE discord_id = ?", (uid,), one=True)
            if not user or user['coins'] < 1:
                return await interaction.response.send_message("❌ **Access Denied.** Insufficient Gacha Coins. (Top-up WL to get more!)", ephemeral=True)
            
            # Deduct 1 coin
            await self.bot.query_db("UPDATE gacha_users SET coins = coins - 1 WHERE discord_id = ?", (uid,))
        
        # 2. Gacha Algorithm
        rarities = ["Normal", "Rare", "Epic", "Legendary", "Jackpot"]
        weights = [94889, 5000, 100, 10, 1]
        drawn = random.choices(rarities, weights=weights, k=1)[0]
        
        points_map = {
            "Normal": random.randint(1, 20),
            "Rare": random.randint(50, 200),
            "Epic": random.randint(500, 1000),
            "Legendary": random.randint(2000, 5000),
            "Jackpot": 10000
        }
        pts = points_map[drawn]
        
        # Save to DB
        now = int(time.time())
        await self.bot.query_db("UPDATE gacha_users SET current_points = current_points + ?, monthly_points = monthly_points + ? WHERE discord_id = ?", (pts, pts, uid))
        await self.bot.query_db("INSERT INTO gacha_logs (discord_id, rarity, points_won, timestamp) VALUES (?, ?, ?, ?)", (uid, drawn, pts, now))
        
        # 3. 💥 The Suspense Animation (Editing Embed dynamically)
        desc_base = f"**User:** {interaction.user.mention}\n**Cost:** `-1 Coin`\n\n"
        
        embed = discord.Embed(title="🔮 INITIALIZING TERMINAL...", description=desc_base + "**[ ▓░░░░ ]** `Connecting to the void...`", color=discord.Color.dark_grey())
        await interaction.response.send_message(embed=embed)
        msg = await interaction.original_response()
        
        await asyncio.sleep(0.8)
        embed.title = "🧬 DECRYPTING MATRIX..."
        embed.description = desc_base + "**[ ▓▓▓░░ ]** `Extracting rarity signal...`"
        embed.color = discord.Color.blue()
        await msg.edit(embed=embed)
        
        await asyncio.sleep(0.8)
        embed.title = "⚡ SIGNAL LOCKED!"
        embed.description = desc_base + "**[ ▓▓▓▓▓ ]** `Decoding complete. Unsealing reward...`"
        embed.color = discord.Color.purple()
        await msg.edit(embed=embed)
        
        await asyncio.sleep(0.8)
        
        # 4. Final Result Reveal
        color_map = {
            "Normal": discord.Color.light_grey(),
            "Rare": discord.Color.teal(),
            "Epic": discord.Color.purple(),
            "Legendary": discord.Color.gold(),
            "Jackpot": discord.Color.red()
        }
        
        emoji_map = {
            "Normal": "⬜",
            "Rare": "🟦",
            "Epic": "🟪",
            "Legendary": "🟨",
            "Jackpot": "🩸"
        }
        
        res_embed = discord.Embed(title="🎉 GACHA RESULT DECODED", color=color_map[drawn])
        res_embed.add_field(name="✨ RARITY", value=f"{emoji_map[drawn]} **{drawn.upper()}**", inline=True)
        res_embed.add_field(name="💰 POINTS WON", value=f"`+{pts}`", inline=True)
        res_embed.set_thumbnail(url=interaction.user.display_avatar.url)
        res_embed.set_footer(text=f"Coins left: {user['coins'] - 1} | Points automatically secured.")
        
        await msg.edit(embed=res_embed)
        
        # 5. Global Announcement for High Tiers
        if drawn in ["Epic", "Legendary", "Jackpot"]:
            ann_channel = self.bot.get_channel(self.bot.CHANNEL_CONFIG.get("STATUS_BOARD", 0))
            if ann_channel:
                msg_txt = f"🎊 **{drawn.upper()} DROP!** {interaction.user.mention} just rolled **{drawn}** and secured `{pts}` Points from the Void Gacha!"
                if drawn in ["Legendary", "Jackpot"]: msg_txt += " @everyone 🔥🔥🔥"
                asyncio.create_task(ann_channel.send(msg_txt))

    # 🔵 Button 2: CASH OUT
    @discord.ui.button(label="💳 Redeem", style=discord.ButtonStyle.primary, custom_id="gacha_cashout_btn")
    async def cashout_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        async with self.bot.buy_lock:
            gu = await self.bot.query_db("SELECT current_points FROM gacha_users WHERE discord_id = ?", (uid,), one=True)
            if not gu or gu['current_points'] <= 0:
                return await interaction.response.send_message("❌ **Action Failed.** You have `0` points available to redeem.", ephemeral=True)
            
            pts = gu['current_points']
            # Transfer Points -> WL
            await self.bot.query_db("UPDATE gacha_users SET current_points = 0 WHERE discord_id = ?", (uid,))
            await self.bot.query_db("UPDATE users SET balance = balance + ? WHERE discord_id = ?", (pts, uid))
            
            embed = discord.Embed(title="💳 Redeem SUCCESSFUL", description=f"Successfully converted `{pts}` Points into **{pts} WL**.\n\nThe funds have been transferred to your main balance.", color=discord.Color.green())
            await interaction.response.send_message(embed=embed, ephemeral=True)

    # ⚪ Button 3: CHECK INVENTORY
    @discord.ui.button(label="📊 INVENTORY", style=discord.ButtonStyle.secondary, custom_id="gacha_stats_btn")
    async def stats_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        user = await self.bot.query_db("SELECT coins, current_points FROM gacha_users WHERE discord_id = ?", (uid,), one=True)
        
        coins = user['coins'] if user else 0
        points = user['current_points'] if user else 0
        
        embed = discord.Embed(title="🎒 YOUR GACHA INVENTORY", color=discord.Color.blurple())
        embed.add_field(name="🪙 Gacha Coins", value=f"**{coins}**", inline=True)
        embed.add_field(name="✨ Current Points", value=f"**{points}**", inline=True)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)


# 🛠️ Gacha Cog Setup
class NativeGachaSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        await self.bot.query_db('''CREATE TABLE IF NOT EXISTS gacha_users (discord_id TEXT PRIMARY KEY, coins INTEGER DEFAULT 0, current_points INTEGER DEFAULT 0, monthly_points INTEGER DEFAULT 0)''')
        await self.bot.query_db('''CREATE TABLE IF NOT EXISTS gacha_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, discord_id TEXT, rarity TEXT, points_won INTEGER, timestamp INTEGER)''')
        print("🎰 Native Discord Gacha System Loaded!")

    # Admin Command to Spawn the Gacha Panel
    @commands.command()
    @commands.has_permissions(administrator=True)
    async def spawngacha(self, ctx):
        try: await ctx.message.delete()
        except: pass
        
        desc = (
            "Welcome to the **Void Gacha Terminal**!\n"
            "Insert **`1 Coin`** to extract points. All points can be redeem to your main WL balance at a `1:1` ratio anytime.\n\n"
            "**📊 DROP RATES & REWARD POOL:**\n"
            "⬜ **NORMAL** ─── `94.8%` ─── *(1 - 20 Pts)*\n"
            "🟦 **RARE** ────── `5.0%` ──── *(50 - 200 Pts)*\n"
            "🟪 **EPIC** ────── `0.1%` ──── *(500 - 1000 Pts)*\n"
            "🟨 **LEGENDARY** ─ `0.01%` ─── *(2000 - 5000 Pts)*\n"
            "🩸 **JACKPOT** ─── `0.001%` ── *(10,000 Pts)*\n\n"
            "*P.S. 1 Gacha Coin is automatically granted for every 1000 WL topped up.*"
        )
        
        embed = discord.Embed(
            title="🔮 VOID GACHA TERMINAL", 
            description=desc, 
            color=0x0f0c29 # 深空暗蓝色
        )
        # 你可以换成任何你喜欢的二次元/赛博朋克 GIF 链接
        embed.set_image(url="https://media.giphy.com/media/l41JUIpYgqf6eUBeE/giphy.gif") 
        embed.set_footer(text="System Online • May RNG be with you")
        
        await ctx.send(embed=embed, view=GachaView(self.bot))

async def setup(bot):
    await bot.add_cog(NativeGachaSystem(bot))