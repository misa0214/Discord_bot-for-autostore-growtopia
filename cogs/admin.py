import discord
from discord.ext import commands
import time
import datetime
import io

class AdminSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def format_currency(self, total_wl):
        total_wl = int(total_wl)
        bgl = total_wl // 10000
        remainder = total_wl % 10000
        dl = remainder // 100
        wl = remainder % 100
        
        parts = []
        if bgl > 0: parts.append(f"**{bgl}** BGL")
        if dl > 0: parts.append(f"**{dl}** DL")
        if wl > 0: parts.append(f"**{wl}** WL")
        
        return " | ".join(parts) if parts else "**0** WL"

    async def refresh_admin_board(self):
        c_id = await self.bot.query_db("SELECT value FROM settings WHERE key='admin_board_channel'", one=True)
        m_id = await self.bot.query_db("SELECT value FROM settings WHERE key='admin_board_msg'", one=True)
        if not c_id or not m_id: return 
        try:
            channel_id = int(c_id["value"])
            channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
            msg = await channel.fetch_message(int(m_id["value"]))
            admins = await self.bot.query_db("SELECT * FROM admin_balances WHERE balance > 0 ORDER BY balance DESC")
            embed = discord.Embed(title="📊 Admin Commission Dashboard", color=discord.Color.gold(), timestamp=datetime.datetime.now())
            if not admins:
                embed.add_field(name="Status", value="✅ Done。", inline=False)
            else:
                for row in admins:
                    formatted_bal = self.format_currency(row['balance'])
                    embed.add_field(name="👤 Admin", value=f"<@{row['discord_id']}>\n💰 待结算: {formatted_bal}", inline=False)
            embed.set_footer(text="Owner Commission System")
            await msg.edit(embed=embed)
        except discord.NotFound:
            print("⚠️ [警告] 提成大屏消息已被删除！请重新使用 !adminboard 生成。")
        except Exception as e:
            print(f"⚠️ Refresh error: {e}")

    @commands.command()
    async def config(self, ctx):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied.")
        settings = await self.bot.query_db("SELECT * FROM settings")
        s_dict = {row['key']: row['value'] for row in settings} if settings else {}
        embed = discord.Embed(title="⚙️ MD STORE Database Configuration", color=discord.Color.dark_theme())
        embed.add_field(name="🌍 Deposit Info", value=f"World: `{s_dict.get('depo_world', 'Not Set')}`\nOwner: `{s_dict.get('depo_owner', 'Not Set')}`", inline=False)
        embed.add_field(name="💳 USDT Addresses", value=f"TRC20: `{s_dict.get('usdt_trc20', 'Not Set')}`\nBEP20: `{s_dict.get('usdt_bep20', 'Not Set')}`\nERC20: `{s_dict.get('usdt_erc20', 'Not Set')}`", inline=False)
        embed.add_field(name="📢 Channels", value=f"Restock: <#{s_dict.get('restock_channel', '0')}>\nLogs: <#{s_dict.get('webhook_log_channel', '0')}>\nAnnounce: <#{s_dict.get('announcement_channel', '0')}>", inline=False)
        embed.add_field(name="🔗 Webhook", value=f"Allowed ID: `{s_dict.get('allowed_webhook', 'Not Set')}`", inline=False)
        await ctx.send(embed=embed)

    @commands.command()
    async def setusdt(self, ctx, network: str, address: str):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied", ephemeral=True)
        net = network.upper()
        if net not in ['TRC20', 'BEP20', 'ERC20']: return await ctx.send("❌ Invalid network. Use TRC20, BEP20, or ERC20.")
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES (?, ?)", (f'usdt_{net.lower()}', address))
        await ctx.send(f"✅ USDT `{net}` address updated to `{address}`!")

    @commands.command()
    async def setchannels(self, ctx, ctype: str, channel_id: str):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied", ephemeral=True)
        ctype = ctype.lower()
        mapping = { 'restock': 'restock_channel', 'log': 'webhook_log_channel', 'announce': 'announcement_channel', 'purchase': 'purchase_log_channel' }
        if ctype not in mapping: return await ctx.send("❌ Invalid type. Use: `restock`, `log`, `announce`, or `purchase`.")
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES (?, ?)", (mapping[ctype], channel_id))
        await ctx.send(f"✅ Channel `{ctype}` updated to `{channel_id}`!")

    @commands.command()
    async def setwebhook(self, ctx, webhook_id: str):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied", ephemeral=True)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('allowed_webhook', ?)", (webhook_id,))
        await ctx.send(f"✅ Allowed webhook updated to `{webhook_id}`!")

    @commands.command()
    async def setdepo(self, ctx, world: str, owner: str):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied", ephemeral=True)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('depo_world', ?)", (world.upper(),))
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('depo_owner', ?)", (owner,))
        await ctx.send(f"✅ **Deposit Info Updated!**\n🌍 World: `{world.upper()}`\n👤 Owner: `{owner}`")

    @commands.command()
    async def addbal(self, ctx, member: discord.Member, amount: float):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        await self.bot.query_db("INSERT OR IGNORE INTO users (discord_id, balance) VALUES (?, 0)", (uid,))
        await self.bot.query_db("UPDATE users SET balance = balance + ? WHERE discord_id = ?", (amount, uid))
        coins_to_add = int(amount // 1000)
        reply_msg = f"✅ Added `{amount} WL` to {member.mention}."
        if coins_to_add > 0:
            await self.bot.query_db("INSERT OR IGNORE INTO gacha_users (discord_id, coins, current_points, monthly_points) VALUES (?, 0, 0, 0)", (uid,))
            await self.bot.query_db("UPDATE gacha_users SET coins = coins + ? WHERE discord_id = ?", (coins_to_add, uid))
            reply_msg += f"\n🎰 并且赠送了 **{coins_to_add} 枚扭蛋币**！"
        await ctx.send(reply_msg)

    @commands.command()
    async def addcoin(self, ctx, member: discord.Member, amount: int):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        await self.bot.query_db("INSERT OR IGNORE INTO gacha_users (discord_id, coins, current_points, monthly_points) VALUES (?, 0, 0, 0)", (uid,))
        await self.bot.query_db("UPDATE gacha_users SET coins = coins + ? WHERE discord_id = ?", (amount, uid))
        await ctx.send(f"🎰 ✅ 成功给 {member.mention} 纯发了 **{amount} 枚扭蛋币**！")

    @commands.command()
    async def rembal(self, ctx, member: discord.Member, amount: float):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        await self.bot.query_db("UPDATE users SET balance = balance - ? WHERE discord_id = ?", (amount, uid))
        await ctx.send(f"✅ Removed `{amount} WL` from {member.mention}.")

    @commands.command()
    async def resetbal(self, ctx, member: discord.Member):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        await self.bot.query_db("UPDATE users SET balance = 0 WHERE discord_id = ?", (uid,))
        await ctx.send(f"✅ {member.mention}'s balance reset to `0 WL`.")

    @commands.command()
    async def checkuser(self, ctx, member: discord.Member):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        user_data = await self.bot.query_db("SELECT balance FROM users WHERE discord_id = ?", (uid,), one=True)
        balance = user_data["balance"] if user_data else 0
        display_balance = int(balance) if balance == int(balance) else balance
        growid_data = await self.bot.query_db("SELECT in_game_name FROM game_names WHERE discord_id = ?", (uid,), one=True)
        grow_id = growid_data["in_game_name"] if growid_data else "Not Linked"
        embed = discord.Embed(title="👤 User Info", color=discord.Color.blue())
        embed.add_field(name="Discord User", value=f"{member.mention} (`{uid}`)", inline=False)
        embed.add_field(name="📝 Linked GrowID", value=f"`{grow_id}`", inline=False)
        embed.add_field(name="💰 Balance", value=f"**{display_balance} WL**", inline=False)
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setname(self, ctx, code: str, *, new_name: str):
        code = code.upper()
        p = await self.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
        if not p: return await ctx.send(f"❌ Product code `{code}` not found in database.")
        old_name = p['name']
        await self.bot.query_db("UPDATE products SET name = ? WHERE code = ?", (new_name, code))
        store_sys = self.bot.get_cog("StoreSystem")
        if store_sys: await store_sys.refresh_all_stores()
        await ctx.send(f"✅ Product name successfully updated!\n🏷️ Old Name: `{old_name}`\n✨ New Name: **{new_name}**\n(Code: `{code}`)")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def unbind(self, ctx, grow_id: str):
        u = await self.bot.query_db("SELECT discord_id FROM game_names WHERE in_game_name = ?", (grow_id,), one=True)
        if not u: return await ctx.send(f"❌ `{grow_id}` not found.")
        await self.bot.query_db("DELETE FROM game_names WHERE in_game_name = ?", (grow_id,))
        await ctx.send(f"✅ Unbound `{grow_id}`!")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def addcat(self, ctx, code: str, name: str, price: float):
        await self.bot.query_db("REPLACE INTO products (code, name, price, stock, type) VALUES (?, ?, ?, '[]', 'acc')", (code.upper(), name, price))
        store_sys = self.bot.get_cog("StoreSystem")
        if store_sys: await store_sys.refresh_all_stores()
        await ctx.send(f"✅ Account Category `{name}` (Code: `{code.upper()}`) created successfully.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setdmmsg(self, ctx, code: str, *, custom_message: str):
        code = code.upper()
        p = await self.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
        if not p: return await ctx.send(f"❌ Product code `{code}` not found.")
        await self.bot.query_db("UPDATE products SET custom_msg = ? WHERE code = ?", (custom_message, code))
        embed = discord.Embed(title="✅ DM Message Updated", description=f"Successfully set custom DM info for **{p['name']}**.", color=discord.Color.green())
        embed.add_field(name="Preview of what buyers will see added:", value=custom_message, inline=False)
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setdmimage(self, ctx, url: str):
        if not url.startswith("http"): return await ctx.send("❌ 图片链接必须以 http 或 https 开头！")
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('dm_image_url', ?)", (url,))
        embed = discord.Embed(title="✅ 私信图片设置成功", description="玩家购买后收到的私信将附带这张图片：", color=discord.Color.green())
        embed.set_image(url=url)
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def cleardmmsg(self, ctx, code: str):
        code = code.upper()
        p = await self.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
        if not p: return await ctx.send(f"❌ Product code `{code}` not found.")
        await self.bot.query_db("UPDATE products SET custom_msg = '' WHERE code = ?", (code,))
        await ctx.send(f"✅ Custom DM message for `{p['name']}` has been cleared!")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def addfarm(self, ctx, code: str, name: str, price: float):
        await self.bot.query_db("REPLACE INTO products (code, name, price, stock, type) VALUES (?, ?, ?, '[]', 'farm')", (code.upper(), name, price))
        store_sys = self.bot.get_cog("StoreSystem")
        if store_sys: await store_sys.refresh_all_stores()
        await ctx.send(f"✅ Farm/World Category `{name}` (Code: `{code.upper()}`) created successfully.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def delprod(self, ctx, code: str):
        code = code.upper()
        p = await self.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
        if not p: return await ctx.send(f"❌ Product code `{code}` not found in database.")
        await self.bot.query_db("DELETE FROM products WHERE code = ?", (code,))
        store_sys = self.bot.get_cog("StoreSystem")
        if store_sys: await store_sys.refresh_all_stores()
        await ctx.send(f"✅ Product `{p['name']}` (Code: `{code}`) has been successfully deleted!")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setprice(self, ctx, code: str, new_price: float):
        code = code.upper()
        p = await self.bot.query_db("SELECT * FROM products WHERE code = ?", (code,), one=True)
        if not p: return await ctx.send(f"❌ Product code `{code}` not found in database.")
        await self.bot.query_db("UPDATE products SET price = ? WHERE code = ?", (new_price, code))
        store_sys = self.bot.get_cog("StoreSystem")
        if store_sys: await store_sys.refresh_all_stores()
        display_price = int(new_price) if new_price.is_integer() else new_price
        await ctx.send(f"✅ Product `{p['name']}` price has been updated to **{display_price} WL**!")

    @commands.command(name="addemoji")
    @commands.has_permissions(manage_expressions=True)
    async def add_emoji_by_url(self, ctx, name: str, url: str):
        import aiohttp
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url) as resp:
                    if resp.status != 200: return await ctx.send("❌ 无法下载图片，请确保链接有效。")
                    image_bytes = await resp.read()
            except Exception as e: return await ctx.send(f"❌ 读取链接失败：{e}")
        try:
            new_emoji = await ctx.guild.create_custom_emoji(name=name, image=image_bytes)
            await ctx.send(f"✅ 成功通过链接添加表情！快试试吧：{new_emoji}")
        except discord.Forbidden: await ctx.send("❌ 我没有权限，请给我「管理表情符号」权限！")
        except discord.HTTPException as e: await ctx.send(f"❌ 添加失败：{e}")

    @commands.command()
    async def checkhistory(self, ctx, member: discord.Member):
        if ctx.author.id not in self.bot.OWNER_IDS and ctx.author.id not in self.bot.AUTHORIZED_ADMINS:
            return await ctx.send("❌ Access Denied", ephemeral=True)
        uid = str(member.id)
        history = await self.bot.query_db("SELECT * FROM history WHERE discord_id = ? ORDER BY timestamp DESC", (uid,))
        if not history: return await ctx.send(f"❌ {member.mention} 没有任何购买记录。")
        content = f"=== 🛒 PURCHASE HISTORY FOR {member.name} ===\n\n"
        for row in history:
            buy_time = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(row['timestamp'] + 8*3600))
            content += f"🕒 Date: {buy_time}\n🎁 Item: {row['item_name']} (Qty: {row['quantity']})\n🔑 Details:\n{row['accounts']}\n" + "-" * 40 + "\n"
        file_bytes = io.BytesIO(content.encode('utf-8'))
        discord_file = discord.File(fp=file_bytes, filename=f"admin_history_{member.name}.txt")
        await ctx.send(f"📜 这是 {member.mention} 的完整购买记录：", file=discord_file)

    @commands.command()
    async def adminboard(self, ctx):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied.", ephemeral=True)
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed = discord.Embed(title="📊 Admin Commission Dashboard", description="Utilazing..", color=discord.Color.gold())
        msg = await ctx.send(embed=embed)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('admin_board_channel', ?)", (str(msg.channel.id),))
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('admin_board_msg', ?)", (str(msg.id),))
        await self.refresh_admin_board()

    @commands.command()
    async def addbaladmin(self, ctx, member: discord.Member, amount: float, currency: str = "WL"):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied.", ephemeral=True)
        curr = currency.upper()
        if curr == "BGL": real_wl = amount * 10000
        elif curr == "DL": real_wl = amount * 100
        elif curr in ["WL", "W"]: real_wl = amount
        else: return await ctx.send("❌ 单位错误！只能使用 `WL`, `DL` 或 `BGL`。", delete_after=5)
        uid = str(member.id)
        await self.bot.query_db("INSERT OR IGNORE INTO admin_balances (discord_id, balance) VALUES (?, 0)", (uid,))
        await self.bot.query_db("UPDATE admin_balances SET balance = balance + ? WHERE discord_id = ?", (real_wl, uid))
        await self.refresh_admin_board()
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        await ctx.send(f"✅ Already {member.mention} add `{amount} {curr}` (={int(real_wl)} WL)。Updated", delete_after=5)

    @commands.command()
    async def cutbaladmin(self, ctx, member: discord.Member, amount: float, currency: str = "WL"):
        if ctx.author.id not in self.bot.OWNER_IDS: return await ctx.send("❌ Access Denied.", ephemeral=True)
        curr = currency.upper()
        if curr == "BGL": real_wl = amount * 10000
        elif curr == "DL": real_wl = amount * 100
        elif curr in ["WL", "W"]: real_wl = amount
        else: return await ctx.send("❌ 单位错误！只能使用 `WL`, `DL` 或 `BGL`。", delete_after=5)
        uid = str(member.id)
        current = await self.bot.query_db("SELECT balance FROM admin_balances WHERE discord_id = ?", (uid,), one=True)
        if not current or current['balance'] < real_wl:
            return await ctx.send(f"❌ 扣除失败！该员工余额不足 `{amount} {curr}`。", delete_after=5)
        await self.bot.query_db("UPDATE admin_balances SET balance = balance - ? WHERE discord_id = ?", (real_wl, uid))
        await self.refresh_admin_board()
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        await ctx.send(f"💸 已扣除 {member.mention} 的 `{amount} {curr}`。大屏已更新！", delete_after=5)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def reload(self, ctx, extension: str):
        try:
            await self.bot.reload_extension(extension)
            await ctx.send(f"✅ 成功重新加载插件: `{extension}.py`！代码已生效！")
        except Exception as e:
            await ctx.send(f"❌ 重新加载失败:\n```py\n{e}\n```")

async def setup(bot):
    await bot.add_cog(AdminSystem(bot))