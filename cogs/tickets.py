import discord
from discord.ext import commands
from discord.ui import Button, View, Modal, TextInput, Select
import asyncio
import os

class TicketControlView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.red, custom_id="close_tkt")
    async def close_btn(self, itr, btn):
        if not itr.user.guild_permissions.administrator: return await itr.response.send_message("❌ Only admins can close tickets.", ephemeral=True)
        await itr.response.send_message("Closing ticket in 3 seconds...", ephemeral=True)
        await asyncio.sleep(3)
        await itr.channel.delete()

class UsdtTicketModal(Modal):
    txid = TextInput(label="TXID / Transaction Hash", placeholder="Paste your 64-character hash here", style=discord.TextStyle.long, required=True)
    amount = TextInput(label="Amount", placeholder="e.g. 50", required=True)

    def __init__(self, network):
        super().__init__(title=f"💳 {network} Deposit Form")
        self.network_chosen = network

    async def on_submit(self, itr):
        await itr.response.defer(ephemeral=True)
        guild = itr.guild
        expected_channel_name = f"usdt-{itr.user.name.lower().replace(' ', '-')}"
        existing_channel = discord.utils.get(guild.text_channels, name=expected_channel_name)
        if existing_channel:
            return await itr.followup.send(f"❌ You already have an open ticket: {existing_channel.mention}. Please close it before opening a new one!", ephemeral=True)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            itr.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        for role in guild.roles:
            if role.permissions.administrator: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
        try: 
            ticket_channel = await guild.create_text_channel(name=f"usdt-{itr.user.name}", overwrites=overwrites)
        except discord.Forbidden: 
            return await itr.followup.send("❌ Bot lacks permission to create channels!", ephemeral=True)

        embed = discord.Embed(title="🧾 New USDT Top-up Request", color=discord.Color.green())
        embed.add_field(name="🌐 Network", value=f"`{self.network_chosen}`", inline=False)
        embed.add_field(name="🔗 TXID", value=f"```\n{self.txid.value}\n```", inline=False)
        embed.add_field(name="💰 Amount", value=f"**{self.amount.value} USDT**", inline=False)
        await ticket_channel.send(f"{itr.user.mention} Admin will verify soon.", embed=embed, view=TicketControlView())
        await itr.followup.send(f"✅ Ticket created! Go to {ticket_channel.mention}", ephemeral=True)

class NetworkSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="TRC20", description="Tron Network", emoji="🟢"),
            discord.SelectOption(label="BEP20", description="Binance Smart Chain", emoji="🟡"),
            discord.SelectOption(label="ERC20", description="Ethereum Network", emoji="🔵")
        ]
        super().__init__(placeholder="👇 Select Network to Open Ticket", min_values=1, max_values=1, options=options, custom_id="network_select")
    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(UsdtTicketModal(self.values[0]))

class TicketPanelView(View):
    def __init__(self): 
        super().__init__(timeout=None)
        self.add_item(NetworkSelect())

class QrisTicketControlView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.red, custom_id="close_qris_tkt")
    async def close_btn(self, itr, btn):
        if itr.user.id not in itr.client.AUTHORIZED_ADMINS and itr.user.id not in itr.client.OWNER_IDS and not itr.user.guild_permissions.administrator: 
            return await itr.response.send_message("❌ You do not have permission to close this ticket!", ephemeral=True)
        await itr.response.send_message("Closing ticket in 3 seconds...", ephemeral=True)
        await asyncio.sleep(3)
        await itr.channel.delete()

class TicketPanelQrisView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="💳 TopUp with QRIS", style=discord.ButtonStyle.green, custom_id="open_qris_ticket")
    async def open_qris(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        expected_channel_name = f"qris-{interaction.user.name.lower().replace(' ', '-')}"
        existing_channel = discord.utils.get(guild.text_channels, name=expected_channel_name)
        if existing_channel:
            return await interaction.followup.send(f"❌ You already have an open ticket: {existing_channel.mention}. Please close it before opening a new one!", ephemeral=True)
        
        admin_a_id = interaction.client.QRIS_ADMIN_A
        admin_b_id = interaction.client.QRIS_ADMIN_B
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        overwrites[discord.Object(id=admin_a_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        overwrites[discord.Object(id=admin_b_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        for role in guild.roles:
            if role.permissions.administrator: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        try:
            ticket_channel = await guild.create_text_channel(name=f"qris-{interaction.user.name}", overwrites=overwrites, reason="User opened a QRIS Top-up Ticket")
        except discord.HTTPException:
            return await interaction.followup.send("❌ Bot lacks permission to create channels!", ephemeral=True)

        embed = discord.Embed(title="🧾 QRIS Top-up Request", description=f"Welcome {interaction.user.mention}!\n\nPlease check the admin schedule below, scan the correct QR code, upload your **Proof of Payment (Screenshot)**, and type the **Amount**.", color=discord.Color.green())
        mention_text = f"🔔 **Admin Working Hours (Server Time):**\n<@{admin_a_id}> : 00:00 - 12:00\n<@{admin_b_id}> : 12:00 - 24:00\n\nPlease wait for the admin currently on duty to verify your payment."
        
        files_to_send = []
        if os.path.exists("28e9241e65d668f83b6983678f92d14f.png"): files_to_send.append(discord.File("28e9241e65d668f83b6983678f92d14f.png", filename="28e9241e65d668f83b6983678f92d14f.png"))
        if os.path.exists("dov.png"): files_to_send.append(discord.File("dov.png", filename="qris_b.png"))
            
        if len(files_to_send) > 0:
            await ticket_channel.send(content=mention_text, embed=embed, files=files_to_send, view=QrisTicketControlView())
        else:
            await ticket_channel.send(content=mention_text + "\n\n*(⚠️ System Warning: QRIS image files not found in the local folder.)*", embed=embed, view=QrisTicketControlView())
        await interaction.followup.send(f"✅ QRIS Ticket created successfully! Go to {ticket_channel.mention}", ephemeral=True)

class ScriptTicketControlView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.red, custom_id="close_script_tkt")
    async def close_btn(self, itr, btn):
        if itr.user.id not in itr.client.AUTHORIZED_ADMINS and itr.user.id not in itr.client.OWNER_IDS and not itr.user.guild_permissions.administrator:
            return await itr.response.send_message("❌ You do not have permission to close this ticket!", ephemeral=True)
        await itr.response.send_message("Closing ticket in 3 seconds...", ephemeral=True)
        await asyncio.sleep(3)
        await itr.channel.delete()

class TicketPanelScriptView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="📜 Open Script Ticket", style=discord.ButtonStyle.primary, custom_id="open_script_ticket")
    async def open_script(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        expected_channel_name = f"script-{interaction.user.name.lower().replace(' ', '-')}"
        existing_channel = discord.utils.get(guild.text_channels, name=expected_channel_name)
        if existing_channel:
            return await interaction.followup.send(f"❌ You already have an open ticket: {existing_channel.mention}. Please close it before opening a new one!", ephemeral=True)
        
        admin_a_id = interaction.client.QRIS_ADMIN_A
        admin_b_id = interaction.client.QRIS_ADMIN_B
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        overwrites[discord.Object(id=admin_a_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        overwrites[discord.Object(id=admin_b_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        for role in guild.roles:
            if role.permissions.administrator: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        try:
            ticket_channel = await guild.create_text_channel(name=f"script-{interaction.user.name}", overwrites=overwrites, reason="User opened a Script Ticket")
        except discord.HTTPException:
            return await interaction.followup.send("❌ Bot lacks permission to create channels!", ephemeral=True)
        
        embed = discord.Embed(title="📜 Script Ticket", description=(f"Welcome {interaction.user.mention}!\n\nPlease describe your **script request** (what you need, errors, screenshots if any). Staff will reply here."), color=discord.Color.blurple())
        send_kw = dict(embed=embed, view=ScriptTicketControlView())
        if interaction.client.SCRIPT_TICKET_OPEN_TEXT: send_kw["content"] = interaction.client.SCRIPT_TICKET_OPEN_TEXT
        await ticket_channel.send(**send_kw)
        await interaction.followup.send(f"✅ Script ticket created! Go to {ticket_channel.mention}", ephemeral=True)

class SupportTicketControlView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.red, custom_id="close_support_tkt")
    async def close_btn(self, itr, btn):
        if itr.user.id not in itr.client.AUTHORIZED_ADMINS and itr.user.id not in itr.client.OWNER_IDS and not itr.user.guild_permissions.administrator:
            return await itr.response.send_message("❌ You do not have permission to close this ticket!", ephemeral=True)
        await itr.response.send_message("Closing ticket in 3 seconds...", ephemeral=True)
        await asyncio.sleep(3)
        await itr.channel.delete()

class TicketPanelSupportView(View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="🎧 Open Support Ticket", style=discord.ButtonStyle.green, custom_id="open_support_ticket")
    async def open_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        expected_channel_name = f"support-{interaction.user.name.lower().replace(' ', '-')}"
        existing_channel = discord.utils.get(guild.text_channels, name=expected_channel_name)
        if existing_channel:
            return await interaction.followup.send(f"❌ You already have an open ticket: {existing_channel.mention}. Please close it before opening a new one!", ephemeral=True)
            
        admin_a_id = interaction.client.QRIS_ADMIN_A
        admin_b_id = interaction.client.QRIS_ADMIN_B
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        overwrites[discord.Object(id=admin_a_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        overwrites[discord.Object(id=admin_b_id)] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        for role in guild.roles:
            if role.permissions.administrator: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        try:
            ticket_channel = await guild.create_text_channel(name=f"support-{interaction.user.name}", overwrites=overwrites, reason="User opened a Support Ticket")
        except discord.HTTPException:
            return await interaction.followup.send("❌ Bot lacks permission to create channels!", ephemeral=True)
        
        embed = discord.Embed(title="🎧 Support Ticket", description=(f"Welcome {interaction.user.mention}!\n\nPlease describe your **issue or question** in detail (GrowID if relevant, screenshots welcome). Staff will help you here."), color=discord.Color.green())
        send_kw = dict(embed=embed, view=SupportTicketControlView())
        if interaction.client.SUPPORT_TICKET_OPEN_TEXT: send_kw["content"] = interaction.client.SUPPORT_TICKET_OPEN_TEXT
        await ticket_channel.send(**send_kw)
        await interaction.followup.send(f"✅ Support ticket created! Go to {ticket_channel.mention}", ephemeral=True)

class TicketSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(TicketPanelView())
        self.bot.add_view(TicketControlView())
        self.bot.add_view(TicketPanelQrisView())
        self.bot.add_view(QrisTicketControlView())
        self.bot.add_view(TicketPanelScriptView())
        self.bot.add_view(ScriptTicketControlView())
        self.bot.add_view(TicketPanelSupportView())
        self.bot.add_view(SupportTicketControlView())

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def ticketpanel(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed = discord.Embed(title="🎫 USDT Deposit Ticket", description="Have you transferred USDT?\nSelect your network from the menu below to submit your **TXID**!", color=discord.Color.blurple())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        await ctx.send(embed=embed, view=TicketPanelView())

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def ticketpanelqris(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed = discord.Embed(title="🎫 QRIS Deposit Ticket", description="Want to Top-up using **QRIS**?\nClick the button below to open a ticket and submit your payment proof!", color=discord.Color.green())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        await ctx.send(embed=embed, view=TicketPanelQrisView())

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def ticketpanelscript(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed = discord.Embed(title="🎫 Script Ticket", description="Need buy a **Premium Script**?\nClick the button below to open a private ticket with staff.", color=discord.Color.blurple())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        await ctx.send(embed=embed, view=TicketPanelScriptView())

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def ticketpanelsupport(self, ctx):
        try: await ctx.message.delete()
        except discord.HTTPException: pass
        embed = discord.Embed(title="🎫 Support Ticket", description="Have a **question or issue**?\nClick the button below to open a private support ticket.", color=discord.Color.green())
        embed.set_image(url="https://media.discordapp.net/attachments/1482683799623041125/1485134799696826479/ezgif-6ad532434ff079b6.gif")
        await ctx.send(embed=embed, view=TicketPanelSupportView())

async def setup(bot):
    await bot.add_cog(TicketSystem(bot))