import discord
from discord.ext import commands
import yt_dlp
import asyncio

# 🎧 YT-DLP 配置
ytdl_format_options = {
    'format': 'bestaudio/best',
    'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': False, 
    'extract_flat': 'in_playlist', # 遇到歌单先拉取列表，防止卡死
    'nocheckcertificate': True,
    'ignoreerrors': True,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0'
}

ffmpeg_options = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn'
}

ytdl = yt_dlp.YoutubeDL(ytdl_format_options)

# ==========================================
# 🎛️ 音乐控制面板 (按钮 UI)
# ==========================================
class MusicController(discord.ui.View):
    def __init__(self, ctx, music_cog):
        super().__init__(timeout=None)
        self.ctx = ctx
        self.music_cog = music_cog

    @discord.ui.button(label="Pause / Resume", emoji="⏯️", style=discord.ButtonStyle.primary)
    async def pause_resume(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        if vc:
            if vc.is_playing():
                vc.pause()
                await interaction.response.send_message("⏸️ 音乐已暂停", ephemeral=True)
            elif vc.is_paused():
                vc.resume()
                await interaction.response.send_message("▶️ 音乐已继续播放", ephemeral=True)
        else:
            await interaction.response.send_message("❌ 机器人不在语音频道", ephemeral=True)

    @discord.ui.button(label="Skip", emoji="⏭️", style=discord.ButtonStyle.secondary)
    async def skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        if vc and vc.is_playing():
            vc.stop() # 停止当前歌曲会自动触发播放下一首
            await interaction.response.send_message("⏭️ 已跳过当前歌曲，正在加载下一首...", ephemeral=True)

    @discord.ui.button(label="Stop & Clear", emoji="⏹️", style=discord.ButtonStyle.danger)
    async def stop(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.guild.voice_client
        if vc:
            self.music_cog.queues[interaction.guild.id] = [] # 清空队列
            self.music_cog.current_song[interaction.guild.id] = None # 清空当前歌曲
            await vc.disconnect()
            await interaction.response.send_message("👋 已清空歌单并离开频道！", ephemeral=True)
            await self.music_cog.update_dashboard(self.ctx) # 刷新面板显示为空

# ==========================================
# 核心 Music Cog
# ==========================================
class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.queues = {}          # 储存各个服务器的排队列表
        self.current_song = {}    # 储存各个服务器当前正在播放的歌
        self.dashboards = {}      # 储存各个服务器的控制面板消息对象

    def get_queue(self, guild_id):
        if guild_id not in self.queues:
            self.queues[guild_id] = []
        return self.queues[guild_id]

    # 🟢 核心功能：刷新并保持显示歌单面板
    async def update_dashboard(self, ctx):
        queue = self.get_queue(ctx.guild.id)
        current = self.current_song.get(ctx.guild.id)

        # 1. 准备好看的 Embed 界面
        embed = discord.Embed(title="🎵 音乐控制台", color=discord.Color.brand_green())
        
        # 正在播放模块
        if current:
            embed.add_field(name="▶️ 正在播放", value=f"**{current}**", inline=False)
        else:
            embed.add_field(name="▶️ 正在播放", value="*当前无音乐播放*", inline=False)

        # 播放列表模块 (只显示前 10 首防止过长报错)
        if len(queue) > 0:
            q_text = ""
            for i, song in enumerate(queue[:10]):
                q_text += f"`{i+1}.` {song['title']}\n"
            if len(queue) > 10:
                q_text += f"\n*...还有 {len(queue) - 10} 首歌在队列中*"
            embed.add_field(name=f"📜 播放列表 (共 {len(queue)} 首)", value=q_text, inline=False)
        else:
            embed.add_field(name="📜 播放列表", value="*队列为空，快用 `!play` 点歌吧！*", inline=False)

        view = MusicController(ctx, self)

        # 2. 如果之前发过面板，直接修改它；如果没有，发一条新的
        if ctx.guild.id in self.dashboards:
            try:
                await self.dashboards[ctx.guild.id].edit(embed=embed, view=view)
                return
            except discord.NotFound:
                pass # 如果消息被别人删了，就走下面的逻辑重新发

        # 发送新面板并记录它的 ID
        msg = await ctx.send(embed=embed, view=view)
        self.dashboards[ctx.guild.id] = msg

    # 🤖 自动防挂机检测
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        vc = member.guild.voice_client
        if not vc:
            return
            
        if len(vc.channel.members) == 1: 
            await asyncio.sleep(60) 
            if vc.is_connected() and len(vc.channel.members) == 1:
                if member.guild.id in self.queues:
                    self.queues[member.guild.id].clear()
                self.current_song[member.guild.id] = None
                await vc.disconnect()
                print(f"[Music] 频道无人，已自动退出 {member.guild.name}")
                # 顺便把控制台也刷新成空
                ctx_mock = type('obj', (object,), {'guild': member.guild, 'channel': self.dashboards.get(member.guild.id).channel if self.dashboards.get(member.guild.id) else None})
                if ctx_mock.channel:
                    await self.update_dashboard(ctx_mock)

    async def play_next(self, ctx):
        queue = self.get_queue(ctx.guild.id)
        if len(queue) > 0:
            next_track = queue.pop(0)
            loop = self.bot.loop or asyncio.get_event_loop()
            try:
                # 正式去拉取音频流
                data = await loop.run_in_executor(None, lambda: ytdl.extract_info(next_track['url'], download=False))
                filename = data['url']
                
                source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(filename, **ffmpeg_options), volume=0.5)
                
                self.current_song[ctx.guild.id] = data['title']
                # 播放时触发下一首的循环
                ctx.voice_client.play(source, after=lambda e: self.bot.loop.create_task(self.play_next(ctx)))
                
                # 🟢 歌曲开始播放，刷新面板！
                await self.update_dashboard(ctx)

            except Exception as e:
                print(f"⚠️ 播放出错: {e}")
                await self.play_next(ctx)
        else:
            self.current_song[ctx.guild.id] = None
            # 🟢 歌单播完了，刷新面板！
            await self.update_dashboard(ctx)

    @commands.command(name="play", help="播放音乐或歌单")
    async def play(self, ctx, *, search: str):
        if ctx.voice_client is None:
            if ctx.author.voice:
                await ctx.author.voice.channel.connect()
            else:
                return await ctx.send("❌ 请先加入一个语音频道！")

        temp_msg = await ctx.send("🔍 正在解析，如果是长歌单可能需要几秒钟...")
        queue = self.get_queue(ctx.guild.id)

        try:
            loop = self.bot.loop or asyncio.get_event_loop()
            data = await loop.run_in_executor(None, lambda: ytdl.extract_info(search, download=False))

            # 📋 处理歌单 (Playlist)
            if 'entries' in data:
                entries = list(data['entries'])
                for entry in entries:
                    if entry: 
                        queue.append({'title': entry.get('title'), 'url': entry.get('url')})
            # 🎵 处理单曲
            else:
                queue.append({'title': data.get('title'), 'url': data.get('url')})

            await temp_msg.delete() # 删掉“正在解析”的提示

            # 如果机器人当前没在唱歌，启动播放引擎
            if not ctx.voice_client.is_playing() and not ctx.voice_client.is_paused():
                await self.play_next(ctx)
            else:
                # 如果机器人正在唱歌，只是把新歌加进队列，那就直接刷新控制台面板
                await self.update_dashboard(ctx)

        except Exception as e:
            await temp_msg.edit(content=f"❌ 解析出错: 可能是链接不支持或受到了区域限制。")

async def setup(bot):
    await bot.add_cog(Music(bot))