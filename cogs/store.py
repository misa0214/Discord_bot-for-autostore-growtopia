import discord
from discord.ext import commands
from discord.ui import Button, View, Modal, TextInput, Select
import json
import time
import asyncio
import io
import datetime

class SoilFarmQuantityModal(Modal):
    qty = TextInput(label="Amount to Purchase", placeholder="e.g., 1", required=True)

    def __init__(self, product_code):
        super().__init__(title="🛒 Enter Quantity")
        self.product_code = product_code

    async def on_submit(self, itr: discord.Interaction):
        uid = str(itr.user.id)
        cd = self.product_code
        try: q = int(self.qty.value)
        except ValueError: return await itr.response.send_message("❌ Invalid quantity format.", ephemeral=True)
        if q <= 0: return await itr.response.send_message("❌ Quantity must be greater than 0.", ephemeral=True)
            
        await itr.response.defer(ephemeral=True)

        async with itr.client.buy_lock:
            p = await itr.client.query_db("SELECT * FROM products WHERE code = ?", (cd,), one=True)
            if not p: return await itr.followup.send("❌ Product does not exist.", ephemeral=True)
            
            stock = json.loads(p["stock"])
            if len(stock) < q: return await itr.followup.send(f"❌ Insufficient stock. Only {len(stock)} available.", ephemeral=True)
            
            user = await itr.client.query_db("SELECT balance FROM users WHERE discord_id = ?", (uid,), one=True)
            total_price = p["price"] * q
            if not user or user["balance"] < total_price:
                return await itr.followup.send(f"❌ Insufficient balance. You need {total_price} WL.", ephemeral=True)
            
            to_send = stock[:q]
            remain = stock[q:]
            acc_text = "\n".join(to_send)
            
            detail_title = "Farm / World Details" if p['type'] == 'farm' else "Account Details"
            
            file_bytes = io.BytesIO(acc_text.encode('utf-8'))
            file_name = f"Delivery_{cd}_{itr.user.id}.txt"
            discord_file = discord.File(fp=file_bytes, filename=file_name)
            
            try:
                base_desc = f"**Item:** {p['name']}\n**Quantity:** {q}\n\n📥 Please download the attached `.txt` file for your {detail_title.lower()}!"
                p_dict = dict(p)
                custom_msg = p_dict.get('custom_msg', '')
                if custom_msg: base_desc += f"\n\n**📌 Extra Info / Notes:**\n{custom_msg.replace('\\n', '\n')}"

                dm_embed = discord.Embed(title="✅ Purchase Successful", description=base_desc, color=discord.Color.green())
                dm_image = await itr.client.get_setting('dm_image_url', '')
                if dm_image: dm_embed.set_image(url=dm_image)

                await itr.user.send(embed=dm_embed, file=discord_file)
            except discord.Forbidden:
                return await itr.followup.send("❌ Please enable Direct Messages (DMs) to receive your items!", ephemeral=True)

            await itr.client.query_db("UPDATE users SET balance = balance - ? WHERE discord_id = ?", (total_price, uid))
            await itr.client.query_db("UPDATE products SET stock = ?, sold = sold + ? WHERE code = ?", (json.dumps(remain), q, cd))
            await itr.client.query_db("INSERT INTO history (discord_id, item_name, quantity, accounts, timestamp) VALUES (?, ?, ?, ?, ?)", (uid, p['name'], q, acc_text, int(time.time())))
            
            log_ch_id = await itr.client.get_setting('purchase_log_channel', '0')
            if log_ch_id != '0':
                try:
                    log_channel = itr.client.get_channel(int(log_ch_id))
                    if log_channel:
                        grow_id_row = await itr.client.query_db("SELECT in_game_name FROM game_names WHERE discord_id = ?", (uid,), one=True)
                        grow_id = grow_id_row["in_game_name"] if grow_id_row else "Unlinked"
                        embed = discord.Embed(title="🛒 Purchase Log", color=discord.Color.green(), timestamp=datetime.datetime.now())
                        embed.add_field(name="👤 Buyer", value=f"{itr.user.mention}\n(`{uid}`)", inline=True)
                        embed.add_field(name="🎮 GrowID", value=f"`{grow_id}`", inline=True)
                        embed.add_field(name="💰 Spend", value=f"**{total_price} WL**", inline=True)
                        embed.add_field(name="🎁 Buyed Item", value=f"**{p['name']}** (x{q})", inline=False)                        
                        await log_channel.send(embed=embed)
                except Exception as e: print(f"⚠️ Log error: {e}")
                
            store_sys = itr.client.get_cog("StoreSystem")
            if store_sys: await store_sys.refresh_all_stores()
            await itr.followup.send(f"✅ Successfully delivered {q} item(s) to your DMs!", ephemeral=True)

class SoilFarmQ3View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="12h", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="24h", style=discord.ButtonStyle.primary)
    async def btn_2(self, itr, btn): await itr.response.send_modal(SoilFarmQuantityModal(self.product_code))

class SoilFarmQ2View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="1 DL", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="5 DL", style=discord.ButtonStyle.primary)
    async def btn_2(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="9 DL", style=discord.ButtonStyle.primary)
    async def btn_3(self, itr, btn):
        embed = discord.Embed(title="📝 Question 3/3", description="**5c. What is the time limit to return the world and let admin check?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=SoilFarmQ3View(self.product_code))

class SoilFarmQ1View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="1 DL", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="5 DL", style=discord.ButtonStyle.primary)
    async def btn_2(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="9 DL", style=discord.ButtonStyle.primary)
    async def btn_3(self, itr, btn):
        embed = discord.Embed(title="📝 Question 2/3", description="**5b. How much is the security deposit refund?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=SoilFarmQ2View(self.product_code))

class SoilFarmRulesView(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    @discord.ui.button(label="I Have Read The Rules. Start Quiz", style=discord.ButtonStyle.success, emoji="✅")
    async def start_quiz_btn(self, itr: discord.Interaction, btn: discord.ui.Button):
        can_click, wait = itr.client.check_cooldown(str(itr.user.id))
        if not can_click: return await itr.response.send_message(f"⏳ Please wait {wait}s.", ephemeral=True)
        embed = discord.Embed(title="📝 Question 1/3", description="**5a. How much is the security deposit?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=SoilFarmQ1View(self.product_code))
        
class DirtFarmQ3View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="#general", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="#ticket", style=discord.ButtonStyle.success)
    async def btn_2(self, itr, btn): await itr.response.send_modal(SoilFarmQuantityModal(self.product_code))
    @discord.ui.button(label="#command", style=discord.ButtonStyle.primary)
    async def btn_3(self, itr, btn): await self.handle_wrong(itr)

class DirtFarmQ2View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="12h", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="24h", style=discord.ButtonStyle.success)
    async def btn_2(self, itr, btn):
        embed = discord.Embed(title="📝 Question 3/3", description="**Where MUST you post reps to activate your warranty?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=DirtFarmQ3View(self.product_code))
    @discord.ui.button(label="48h", style=discord.ButtonStyle.primary)
    async def btn_3(self, itr, btn): await self.handle_wrong(itr)

class DirtFarmQ1View(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    async def handle_wrong(self, itr: discord.Interaction):
        embed = discord.Embed(title="❌ Wrong Answer!", description="Purchase cancelled. Please read the rules and try again.", color=discord.Color.red())
        await itr.response.edit_message(embed=embed, view=None)
    @discord.ui.button(label="SL (Small Lock)", style=discord.ButtonStyle.primary)
    async def btn_1(self, itr, btn): await self.handle_wrong(itr)
    @discord.ui.button(label="WL (World Lock)", style=discord.ButtonStyle.success)
    async def btn_2(self, itr, btn):
        embed = discord.Embed(title="📝 Question 2/3", description="**How long is the warranty valid after purchase?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=DirtFarmQ2View(self.product_code))
    @discord.ui.button(label="BGL (Blue Gem Lock)", style=discord.ButtonStyle.primary)
    async def btn_3(self, itr, btn): await self.handle_wrong(itr)

class DirtFarmRulesView(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code
    @discord.ui.button(label="I Have Read The Rules. Start Quiz", style=discord.ButtonStyle.success, emoji="✅")
    async def start_quiz_btn(self, itr: discord.Interaction, btn: discord.ui.Button):
        can_click, wait = itr.client.check_cooldown(str(itr.user.id))
        if not can_click: return await itr.response.send_message(f"⏳ Please wait {wait}s.", ephemeral=True)
        embed = discord.Embed(title="📝 Question 1/3", description="**What MUST you place immediately to secure your Dirt Farm?**", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=DirtFarmQ1View(self.product_code))

class UsdtAddressView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🟢 TRC20", style=discord.ButtonStyle.success, custom_id="addr_trc20")
    async def trc20(self, itr, btn):
        addr = await itr.client.get_setting('usdt_trc20', 'Not Set')
        embed = discord.Embed(title="🟢 TRC20 (Tron) Address", description="👇 Click below to copy!\n💡 *After transferring, open a Ticket!*", color=discord.Color.green())
        await itr.response.edit_message(embed=embed, view=None)
        await itr.followup.send(f"`{addr}`", ephemeral=True)

    @discord.ui.button(label="🟡 BEP20", style=discord.ButtonStyle.secondary, custom_id="addr_bep20")
    async def bep20(self, itr, btn):
        addr = await itr.client.get_setting('usdt_bep20', 'Not Set')
        embed = discord.Embed(title="🟡 BEP20 (BSC) Address", description="👇 Click below to copy!\n💡 *After transferring, open a Ticket!*", color=discord.Color.gold())
        await itr.response.edit_message(embed=embed, view=None)
        await itr.followup.send(f"`{addr}`", ephemeral=True)

    @discord.ui.button(label="🔵 ERC20", style=discord.ButtonStyle.primary, custom_id="addr_erc20")
    async def erc20(self, itr, btn):
        addr = await itr.client.get_setting('usdt_erc20', 'Not Set')
        embed = discord.Embed(title="🔵 ERC20 (Ethereum) Address", description="👇 Click below to copy!\n💡 *After transferring, open a Ticket!*", color=discord.Color.blue())
        await itr.response.edit_message(embed=embed, view=None)
        await itr.followup.send(f"`{addr}`", ephemeral=True)

class FunctionSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Set User", description="Set your username first before Depo", emoji="📝", value="set_user"),
            discord.SelectOption(label="Deposit", description="Know the Deposit Details", emoji="<a:yellowearth:1482726266896515274>", value="deposit"),
            discord.SelectOption(label="Balance", description="Show your account balance", emoji="📊", value="balance"),
            discord.SelectOption(label="My Orders", description="Show Ur Purchase History", emoji="📜", value="my_orders"),
            discord.SelectOption(label="USDT", description="Purchase Using USDT", emoji="💳", value="usdt")
        ]
        super().__init__(placeholder="🔎 Selected Menu...", min_values=1, max_values=1, options=options, custom_id="func_select")

    async def callback(self, itr: discord.Interaction):
        val = self.values[0]
        uid = str(itr.user.id)
        can_click, wait = itr.client.check_cooldown(uid)
        if not can_click: return await itr.response.send_message(f"⏳ Please wait {wait}s.", ephemeral=True)

        if val == "set_user":
            modal = Modal(title="📝 Link GrowID")
            modal.add_item(TextInput(label="GrowID", placeholder="Enter your in-game name", required=True))
            async def on_modal_submit(interaction):
                gname = modal.children[0].value
                uid = str(interaction.user.id)
                exist = await interaction.client.query_db("SELECT * FROM game_names WHERE in_game_name = ?", (gname,), one=True)
                if exist and exist["discord_id"] != uid: 
                    return await interaction.response.send_message("❌ This name is already linked to another account!", ephemeral=True)
                await interaction.client.query_db("INSERT OR IGNORE INTO users (discord_id, balance) VALUES (?, 0)", (uid,))
                await interaction.client.query_db("REPLACE INTO game_names (in_game_name, discord_id) VALUES (?, ?)", (gname, uid))
                
                w_row = await interaction.client.query_db("SELECT value FROM settings WHERE key='depo_world'", one=True)
                depo_world = w_row['value'] if w_row else 'NOT_SET'
                await interaction.response.send_message(f"✅ **Successfully linked!**\n👤 Registered GrowID: `{gname}`\n🌍 Deposit World: **{depo_world}**", ephemeral=True)
            modal.on_submit = on_modal_submit
            await itr.response.send_modal(modal)

        elif val == "deposit":
            u = await itr.client.query_db("SELECT in_game_name FROM game_names WHERE discord_id = ?", (uid,))
            if not u: await itr.response.send_message("❌ Please select `Set User` first.", ephemeral=True)
            else:
                w_row = await itr.client.get_setting('depo_world', 'NOT_SET')
                o_row = await itr.client.get_setting('depo_owner', 'NOT_SET')
                await itr.response.send_message(f"📥 Deposit World: **{w_row}** | Owner: **{o_row}**", ephemeral=True)

        elif val == "balance":
            u = await itr.client.query_db("SELECT balance FROM users WHERE discord_id = ?", (uid,), one=True)
            balance = u['balance'] if u else 0
            display_balance = int(balance) if balance == int(balance) else balance
            await itr.response.send_message(f"💰 Balance: **{display_balance} WL**", ephemeral=True)

        elif val == "my_orders":
            history = await itr.client.query_db("SELECT * FROM history WHERE discord_id = ? ORDER BY timestamp DESC", (uid,))
            if not history: return await itr.response.send_message("❌ You have no purchase history.", ephemeral=True)
            await itr.response.defer(ephemeral=True)
            content = "=== 🛒 YOUR PURCHASE HISTORY ===\n\n"
            for row in history:
                buy_time = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(row['timestamp'] + 8*3600))
                content += f"🕒 Date: {buy_time}\n🎁 Item: {row['item_name']} (Qty: {row['quantity']})\n🔑 Details:\n{row['accounts']}\n" + "-" * 40 + "\n"
            file_bytes = io.BytesIO(content.encode('utf-8'))
            discord_file = discord.File(fp=file_bytes, filename=f"history_{uid}.txt")
            try:
                await itr.user.send("📜 Here is your complete purchase history:", file=discord_file)
                await itr.followup.send("✅ Your complete purchase history has been sent to your DMs!", ephemeral=True)
            except discord.Forbidden:
                await itr.followup.send("❌ Please enable Direct Messages (DMs) to receive your history.", ephemeral=True)

        elif val == "usdt":
            embed = discord.Embed(title="💳 Choose USDT Network", description="Please select the network you want to use below:", color=discord.Color.blue())
            await itr.response.send_message(embed=embed, view=UsdtAddressView(), ephemeral=True)

class AcceptRulesView(View):
    def __init__(self, product_code):
        super().__init__(timeout=None)
        self.product_code = product_code

    @discord.ui.button(label="✅ I Have Read & Agree", style=discord.ButtonStyle.primary)
    async def agree_btn(self, itr: discord.Interaction, btn: discord.ui.Button):
        can_click, wait = itr.client.check_cooldown(str(itr.user.id))
        if not can_click: return await itr.response.send_message(f"⏳ Please wait {wait}s.", ephemeral=True)
        await itr.response.send_modal(SoilFarmQuantityModal(self.product_code))

class ProductSelect(discord.ui.Select):
    def __init__(self, products):
        options = []
        for p in products:
            stock = json.loads(p['stock']) if p['stock'] else []
            if len(stock) > 0:
                price_display = int(p['price']) if p['price'].is_integer() else p['price']
                options.append(discord.SelectOption(label=p['name'], description=f"Stock: {len(stock)} | Price: {price_display} WL", value=p['code'], emoji="🛒"))
        if not options:
            options.append(discord.SelectOption(label="Out of Stock", description="Check back later!", value="none"))
            super().__init__(placeholder="🛒 Currently Out of Stock...", min_values=1, max_values=1, options=options, disabled=True, custom_id="prod_select")
        else:
            super().__init__(placeholder="🛒 Click Here to Order Product...", min_values=1, max_values=1, options=options, custom_id="prod_select")

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none": return
        can_click, wait = interaction.client.check_cooldown(str(interaction.user.id))
        if not can_click: return await interaction.response.send_message(f"⏳ Please wait {wait}s.", ephemeral=True)
        
        product_code = self.values[0].upper()

        if "SOIL" in product_code:
            embed = discord.Embed(
                title="📜 SOIL FARM RENTAL AGREEMENT 📜",
                description=("**⚠️ MUST READ BEFORE RENTING. IGNORING RULES = LOSS OF DEPOSIT ⚠️**\n\n**🌾 1. WORLD DETAILS:**\n• **Type:** PUBLIC WORLD\n• **Contents:** 1x WL, 1x SL, 1x Door, 2x House Entrance, 1x Signal Jammer, Wood Plat.\n\n**🚨 2. THE GOLDEN RULES:**\nThis is a Public World. The House Entrance is already secured with our Small Lock (SL).\n• **DO NOT** change or alter the DOOR ID provided to you.\n• **DO NOT** place any extra or additional Doors in the world.\n\n**💰 3. DEPOSIT & TIME LIMIT (The Quiz):**\n╰➤ **Security deposit:** **9 DL**\n╰➤ **Security deposit refund:** **9 DL**\n╰➤ **Time limit:** Return world & let admin check within **24h**.\n\n**❌ 4. DEPOSIT FORFEITURE (NO REFUND):**\nYour 9 DL deposit will be **100% FORFEITED** if you:\n1. Place any extra/additional Doors anywhere in the world.\n2. Change, modify, or break the original Door ID.\n3. Steal or alter original items (Signal Jammer, SL, etc.).\n4. Fail to return the world within the **24-hour** limit.\n\n**⚖️ 5. ADMIN RIGHTS:**\nAdmins will forcefully reclaim the world without a refund if any rule is broken. All admin decisions are final.\n\n**👇 Click the button below to prove you've read the rules and take the quiz!**"),
                color=discord.Color.dark_theme()
            )
            await interaction.response.send_message(embed=embed, view=SoilFarmRulesView(product_code), ephemeral=True)
        elif "DFNOLOCK" in product_code:
            embed = discord.Embed(
                title="📜 DIRT FARM PURCHASE AGREEMENT 📜",
                description=("**⚠️ MUST READ BEFORE BUYING ⚠️**\n\n**🪨 1. WORLD DETAILS:**\n• **Type:** DIRT FARM 5 LETTER VIA PUT LOCK\n• **Contents:** 1x Signal Jammer, Rockplat, 2x House Entrance.\n\n**🚨 2. IMPORTANT ACTION REQUIRED:**\nIf you purchase via the 'Put Lock' method, you **MUST** change the Door ID and place a **World Lock (WL)** immediately to secure your world.\n\n**🛡️ 3. WARRANTY TERMS (24 HOURS):**\n• Valid for **24 hours** after purchase.\n• Signal Jammer is missing.\n• Signal Jammer is present but not active.\n• Direct errors caused by the bot system\n• **Condition:** Warranty is ONLY valid if you post a reputation (reps) in <#1485290686591926474>.\n• Covers bot system errors (e.g., Signal Jammer missing/inactive).\n\n**⚠️ 4. REFUND & SUPPORT POLICY:**\nIf the bot delivers an already locked world or wrong design:\n╰➤ Please Open Ticket Support in <#1485290686591926474>.\n╰➤ Refunds will be provided in the form of **Store Balance**.\n\n**👇 Click the button below to prove you've read the rules and take the quiz!**"),
                color=discord.Color.dark_theme()
            )
            await interaction.response.send_message(embed=embed, view=DirtFarmRulesView(product_code), ephemeral=True)
        elif product_code in ["PFID", "DFID"]:
            title = "📜 PEPPER FARM AGREEMENT 📜" if "PF" in product_code else "📜 DIRT FARM 10-12L AGREEMENT 📜"
            items = "• **Contents:** 1x WL, 1x SL, 1x Door, 2x House, 1x Jammer, Wood Plat." if "PF" in product_code else "• **Contents:** 1x WL, 1x SL, 1x Jammer, Rock Plat."
            embed = discord.Embed(
                title=title,
                description=(f"**⚠️ TERMS OF PURCHASE ⚠️**\n\n**📦 WORLD DETAILS:**\n{items}\n\n**✅ YOU ARE ALLOWED TO:**\n• **Change the DOOR ID** to secure your world.\n• Customize the world as you wish after purchase.\n\n**🛡️WARRANTY TERMS (24 HOURS):**\n• Valid for **24 hours** after purchase.\n• Signal Jammer is missing.\n• Signal Jammer is present but not active.\n• Direct errors caused by the bot system\n• **Condition:** Warranty is ONLY valid if you post a reputation (reps) in <#1485290686591926474>.\n**👇 Click the blue button to Agree and Buy!**"),
                color=discord.Color.blue()
            )
            await interaction.response.send_message(embed=embed, view=AcceptRulesView(product_code), ephemeral=True)
        else:
            await interaction.response.send_modal(SoilFarmQuantityModal(product_code))

class StoreDashboardView(View):
    def __init__(self, store_type, products):
        super().__init__(timeout=None)
        self.add_item(FunctionSelect())
        self.add_item(ProductSelect(products))

class VerifyView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Click To Verify", style=discord.ButtonStyle.success, emoji="✅", custom_id="server_verify_btn")
    async def verify_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = interaction.guild.get_role(interaction.client.ROLE_CONFIG["VERIFY_ROLE"])
        if not role: return await interaction.response.send_message("❌ Cannot find the role! Please contact admin.", ephemeral=True)
        if role in interaction.user.roles: await interaction.response.send_message("⚠️ You are already verified!", ephemeral=True)
        else:
            try:
                await interaction.user.add_roles(role)
                await interaction.response.send_message("<a:nice:1482725804021518448> **Verification Successful!** Welcome to the server!", ephemeral=True)
            except discord.Forbidden: await interaction.response.send_message("❌ Bot is missing permissions to assign roles!", ephemeral=True)

class StoreSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(UsdtAddressView())
        self.bot.add_view(VerifyView())

    async def get_store_components(self, store_type='acc'):
        current_time = int(time.time())
        title = "🛒 REALTIME STOCK • ACCOUNT 🛒" if store_type == 'acc' else "🌾 REALTIME STOCK • FARM & WORLD 🌍"
        embed = discord.Embed(title=title, description=f"Last Update: <t:{current_time}:R>", color=discord.Color.from_rgb(30, 30, 36) if store_type == 'acc' else discord.Color.green())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        products = await self.bot.query_db("SELECT * FROM products WHERE type = ?", (store_type,))
        
        if not products:
            embed.add_field(name="Notice", value="Currently out of stock.", inline=False)
            return embed, StoreDashboardView(store_type, [])

        for p in products:
            stock_list = json.loads(p["stock"]) if p["stock"] else []
            stock_display = f"<a:HAVESTOCK:1485140263323176970> **{len(stock_list)}**" if len(stock_list) > 0 else "<a:NO:1485138875692089515> **Out of Stock**"
            price_display = int(p['price']) if p['price'].is_integer() else p['price']
            embed.add_field(name=f"✨ **{p['name']}**", value=f"» Code : **{p['code']}**\n» Stock : {stock_display}\n» Price : **{price_display} WL**\n» Sold : **{p['sold']}**", inline=False)
        return embed, StoreDashboardView(store_type, products)

    async def refresh_all_stores(self):
        for stype in ['store', 'farm']:
            c_id = await self.bot.query_db(f"SELECT value FROM settings WHERE key='{stype}_channel_id'", one=True)
            m_id = await self.bot.query_db(f"SELECT value FROM settings WHERE key='{stype}_message_id'", one=True)
            if c_id and m_id:
                try:
                    channel_id = int(c_id["value"])
                    channel = self.bot.get_channel(channel_id)
                    if channel is None: channel = await self.bot.fetch_channel(channel_id)
                    msg = await channel.fetch_message(int(m_id["value"]))
                    embed, view = await self.get_store_components('acc' if stype=='store' else 'farm')
                    await msg.edit(embed=embed, view=view)
                except discord.NotFound: pass
                except Exception as e: print(f"⚠️ [商店更新错误] 更新 {stype} 失败: {e}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def store(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed, view = await self.get_store_components('acc')
        msg = await ctx.send(embed=embed, view=view)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('store_channel_id', ?)", (str(msg.channel.id),))
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('store_message_id', ?)", (str(msg.id),))

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def farmstore(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed, view = await self.get_store_components('farm')
        msg = await ctx.send(embed=embed, view=view)
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('farm_channel_id', ?)", (str(msg.channel.id),))
        await self.bot.query_db("REPLACE INTO settings (key, value) VALUES ('farm_message_id', ?)", (str(msg.id),))

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def sendverify(self, ctx):
        channel = self.bot.get_channel(self.bot.CHANNEL_CONFIG["VERIFY_PANEL"])
        if channel:
            embed = discord.Embed(title="🛡️ Server Verification", description="Welcome!\n**Please click the ✅ button below to verify yourself.**", color=0x2ecc71)
            await channel.send(embed=embed, view=VerifyView())
            await ctx.send("✅ Verification panel successfully sent!", ephemeral=True)

async def setup(bot):
    await bot.add_cog(StoreSystem(bot))