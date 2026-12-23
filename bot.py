import os, sqlite3, time
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
load_dotenv()
BASE=Path(__file__).resolve().parent
db=sqlite3.connect(os.getenv('DB_PATH',str(BASE/'store.db')))
db.executescript('''CREATE TABLE IF NOT EXISTS settings(g INTEGER,k TEXT,v TEXT,PRIMARY KEY(g,k)); CREATE TABLE IF NOT EXISTS subs(id INTEGER PRIMARY KEY,g INTEGER,u INTEGER,ends INTEGER); CREATE TABLE IF NOT EXISTS menu(g INTEGER,n TEXT,d TEXT,e TEXT,body TEXT,PRIMARY KEY(g,n));''')
db.execute('CREATE TABLE IF NOT EXISTS review_log(id INTEGER PRIMARY KEY,g INTEGER,u INTEGER,days INTEGER,stars INTEGER,feedback TEXT,created INTEGER,message INTEGER)'); db.commit()
def get(g,k,default=''):
 r=db.execute('SELECT v FROM settings WHERE g=? AND k=?',(g,k)).fetchone(); return r[0] if r else default
def put(g,k,v):
 db.execute('INSERT OR REPLACE INTO settings VALUES(?,?,?)',(g,k,str(v))); db.commit()
def admin(i): return i.guild is not None and i.user.guild_permissions.administrator
async def reply(i,s):
 if i.response.is_done(): await i.followup.send(s,ephemeral=True,allowed_mentions=discord.AllowedMentions.none())
 else: await i.response.send_message(s,ephemeral=True,allowed_mentions=discord.AllowedMentions.none())
def emb(title=None,desc=None): return discord.Embed(title=title,description=desc,color=0x368fff)
def customer(i): return i.guild and any(r.id==int(get(i.guild_id,'customer','0')) for r in i.user.roles)
def options(g):
 return [discord.SelectOption(label='اشتراكي',value='sub',description='عرض الوقت المتبقي')] + [discord.SelectOption(label=n,value='m:'+n,description=d or None,emoji=e or None) for n,d,e in db.execute('SELECT n,d,e FROM menu WHERE g=? ORDER BY n',(g,))]
class Menu(discord.ui.Select):
 def __init__(self,g): super().__init__(custom_id='v2:menu',placeholder='اختر القسم المناسب',options=options(g))
 async def callback(self,i):
  if self.values[0]=='sub':
   rows=db.execute('SELECT ends FROM subs WHERE g=? AND u=? ORDER BY ends DESC',(i.guild_id,i.user.id)).fetchall()
   now=int(time.time()); lines=[]
   for (end,) in rows[:15]:
    d,r=divmod(max(0,end-now),86400); h,r=divmod(r,3600); m=r//60
    lines.append(f'**{d} يوم، {h} ساعة، {m} دقيقة** • <t:{end}:F>' if end>now else f'منتهي • <t:{end}:F>')
   await i.response.send_message(embed=emb('اشتراكي','\n'.join(lines) or 'لا يوجد لديك اشتراك مسجل.'),ephemeral=True)
  else:
   r=db.execute('SELECT body FROM menu WHERE g=? AND n=?',(i.guild_id,self.values[0][2:])).fetchone()
   await reply(i,r[0] if r else 'القسم غير موجود.')
  try: await i.message.edit(view=Panel(i.guild_id))
  except discord.HTTPException: pass
class Panel(discord.ui.View):
 def __init__(self,g): super().__init__(timeout=None); self.add_item(Menu(g))
class Review(discord.ui.Modal,title='تقييم المتجر'):
 def __init__(self,days):
  super().__init__(); self.days=days
 stars=discord.ui.TextInput(label='عدد النجوم من 1 إلى 5',max_length=1)
 feedback=discord.ui.TextInput(label='رأيك',style=discord.TextStyle.paragraph,max_length=1000)
 async def on_submit(self,i):
  if not customer(i): return await reply(i,'التقييم للعملاء فقط.')
  try: n=int(str(self.stars))
  except ValueError: return await reply(i,'اختر رقماً من 1 إلى 5.')
  if not 1<=n<=5: return await reply(i,'اختر رقماً من 1 إلى 5.')
  ch=i.guild.get_channel(int(get(i.guild_id,'reviews','0')))
  if not ch: return await reply(i,'لم يتم تحديد روم التقييمات.')
  await i.response.defer(ephemeral=True)
  e=emb('✦ New Customer Review'); e.add_field(name='Customer',value=i.user.mention,inline=False); e.add_field(name='Rating',value='⭐'*n,inline=False); e.add_field(name='Duration',value={1:'يوم',7:'أسبوع',30:'شهر'}[self.days],inline=False); e.add_field(name='Feedback',value=str(self.feedback),inline=False); e.set_thumbnail(url=i.user.display_avatar.url); e.set_footer(text='VIAGRA STORE • Verified Customer'); e.timestamp=discord.utils.utcnow()
  url=get(i.guild_id,'review_image'); kwargs={}
  if url and Path(url).is_file():
   path=Path(url); e.set_image(url='attachment://'+path.name); kwargs['file']=discord.File(path)
  elif url.startswith('https://'): e.set_image(url=url)
  elif (BASE/'review.png').exists(): e.set_image(url='attachment://review.png'); kwargs['file']=discord.File(BASE/'review.png')
  msg=await ch.send(embed=e,allowed_mentions=discord.AllowedMentions.none(),**kwargs); db.execute('INSERT INTO review_log(g,u,days,stars,feedback,created,message) VALUES(?,?,?,?,?,?,?)',(i.guild_id,i.user.id,self.days,n,str(self.feedback),int(time.time()),msg.id)); db.commit(); await reply(i,'تم إرسال تقييمك.')
class DurationView(discord.ui.View):
 def __init__(self): super().__init__(timeout=180)
 @discord.ui.select(placeholder='اختر مدة المنتج',options=[discord.SelectOption(label=n,value=str(d)) for n,d in [('يوم',1),('أسبوع',7),('شهر',30)]])
 async def choose(self,i,select):
  if not customer(i): return await reply(i,'التقييم للعملاء فقط.')
  await i.response.send_modal(Review(int(select.values[0])))
class ReviewButton(discord.ui.View):
 def __init__(self): super().__init__(timeout=None)
 @discord.ui.button(label='تقييم المتجر',style=discord.ButtonStyle.primary,custom_id='v3:review')
 async def start(self,i,button):
  if not customer(i): return await reply(i,'التقييم للعملاء فقط.')
  await i.response.send_message('اختر مدة المنتج:',view=DurationView(),ephemeral=True)
class Bot(commands.Bot):
 async def setup_hook(self):
  self.add_view(ReviewButton())
  guild=os.getenv('GUILD_ID');
  if guild:
   g=discord.Object(id=int(guild)); self.tree.copy_global_to(guild=g); await self.tree.sync(guild=g)
  else: await self.tree.sync()
  for (g,c,m) in [(g,int(get(g,'panel_channel','0')),int(get(g,'panel_message','0'))) for (g,) in db.execute('SELECT DISTINCT g FROM settings').fetchall()]:
   if m: self.add_view(Panel(g),message_id=m)
intents=discord.Intents.default(); intents.message_content=True
bot=Bot(command_prefix='!',intents=intents)
@bot.event
async def on_message(message):
 if message.author.bot or not message.guild: return
 if message.content.strip()=='تقييم':
  await message.channel.send('شاركنا تجربتك مع المتجر.',view=ReviewButton())
 await bot.process_commands(message)
@bot.tree.command(name='اعدادات',description='تحديد رتبة العملاء وروم التقييمات والصور')
@app_commands.default_permissions(administrator=True)
async def setup(i:discord.Interaction,customer_role:discord.Role,reviews:discord.TextChannel,panel_image:discord.Attachment=None,review_image:discord.Attachment=None):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 put(i.guild_id,'customer',customer_role.id); put(i.guild_id,'reviews',reviews.id)
 for k,a in [('panel_image',panel_image),('review_image',review_image)]:
  if a:
   if not a.content_type or not a.content_type.startswith('image/'): return await reply(i,'اختر صورة.')
   path=BASE/f'{k}-{i.guild_id}.png'; await a.save(path); put(i.guild_id,k,str(path))
 await reply(i,'تم حفظ الإعدادات.')
async def publish(i):
 g=i.guild_id; path=Path(get(g,'panel_image',str(BASE/'panel.webp'))); e=emb(); e.set_image(url='attachment://'+path.name)
 msg=await i.channel.send(embed=e,file=discord.File(path),view=Panel(g)); put(g,'panel_channel',msg.channel.id); put(g,'panel_message',msg.id)
async def refresh(i):
 g=i.guild_id; c=i.guild.get_channel(int(get(g,'panel_channel','0'))); m=int(get(g,'panel_message','0'))
 if c and m:
  try: msg=await c.fetch_message(m); await msg.edit(view=Panel(g))
  except discord.HTTPException: return False
 return True
@bot.tree.command(name='لوحة-العملاء',description='نشر لوحة العملاء في الروم الحالي')
@app_commands.default_permissions(administrator=True)
async def panel(i:discord.Interaction):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 await i.response.defer(ephemeral=True); await publish(i); await reply(i,'تم النشر. احذف اللوحات القديمة إن وجدت.')
async def save_menu(i,name,description,emoji,content,edit):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 if not 1<=len(name)<=98 or len(description)>100 or len(content)>1900: return await reply(i,'الاسم 98 حرفاً والوصف 100 والمحتوى 1900 كحد أقصى.')
 if name=='اشتراكي': return await reply(i,'هذا قسم ثابت.')
 exists=db.execute('SELECT 1 FROM menu WHERE g=? AND n=?',(i.guild_id,name)).fetchone()
 if edit and not exists: return await reply(i,'القسم غير موجود.')
 if not exists and len(options(i.guild_id))>=25: return await reply(i,'الحد 25 قسماً.')
 try: discord.SelectOption(label=name,emoji=emoji or None)
 except Exception: return await reply(i,'الإيموجي غير صالح.')
 db.execute('INSERT OR REPLACE INTO menu VALUES(?,?,?,?,?)',(i.guild_id,name,description,emoji,content.replace('\\n','\n'))); db.commit(); ok=await refresh(i); await reply(i,'تم الحفظ.' if ok else 'تم الحفظ، أعد نشر اللوحة.')
@bot.tree.command(name='اضافة-قسم',description='إضافة قسم للقائمة')
@app_commands.default_permissions(administrator=True)
async def addmenu(i:discord.Interaction,name:str,description:str,emoji:str,content:str): await save_menu(i,name,description,emoji,content,False)
@bot.tree.command(name='تعديل-قسم',description='تعديل قسم موجود')
@app_commands.default_permissions(administrator=True)
async def editmenu(i:discord.Interaction,name:str,description:str,emoji:str,content:str): await save_menu(i,name,description,emoji,content,True)
@bot.tree.command(name='حذف-قسم',description='حذف قسم من القائمة')
@app_commands.default_permissions(administrator=True)
async def delmenu(i:discord.Interaction,name:str):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 db.execute('DELETE FROM menu WHERE g=? AND n=?',(i.guild_id,name)); db.commit(); await refresh(i); await reply(i,'تم الحذف.')
async def grant(i,member):
 role=i.guild.get_role(int(get(i.guild_id,'customer','0')))
 if not role or role>=i.guild.me.top_role or not i.guild.me.guild_permissions.manage_roles: await reply(i,'حدد رتبة العملاء واجعل رتبة البوت أعلى منها مع صلاحية إدارة الرتب.'); return False
 await member.add_roles(role,reason='Customer'); return True
choices=[app_commands.Choice(name=n,value=v) for n,v in [('يوم',1),('أسبوع',7),('شهر (30 يوم)',30),('مخصصة',0)]]
async def subscription(i,member,duration,custom_days,extend):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 days=duration.value or custom_days
 if not days or not 1<=days<=3650: return await reply(i,'حدد مدة صحيحة من 1 إلى 3650 يوم.')
 await i.response.defer(ephemeral=True)
 if not await grant(i,member): return
 now=int(time.time()); r=db.execute('SELECT id,ends FROM subs WHERE g=? AND u=? AND ends>? ORDER BY ends DESC LIMIT 1',(i.guild_id,member.id,now)).fetchone()
 if extend and r:
  end=r[1]+days*86400; db.execute('UPDATE subs SET ends=? WHERE id=?',(end,r[0]))
 else:
  end=now+days*86400; db.execute('INSERT INTO subs(g,u,ends) VALUES(?,?,?)',(i.guild_id,member.id,end))
 db.commit(); await reply(i,f'تم تسجيل اشتراك {member.mention} لمدة {days} يوم. الانتهاء <t:{end}:F>')
@bot.tree.command(name='اضافة-اشتراك',description='إضافة اشتراك لشخص')
@app_commands.default_permissions(administrator=True)
@app_commands.choices(duration=choices)
async def addsub(i:discord.Interaction,member:discord.Member,duration:app_commands.Choice[int],custom_days:int=0): await subscription(i,member,duration,custom_days,False)
@bot.tree.command(name='تمديد-اشتراك',description='تمديد أحدث اشتراك نشط')
@app_commands.default_permissions(administrator=True)
@app_commands.choices(duration=choices)
async def extendsub(i:discord.Interaction,member:discord.Member,duration:app_commands.Choice[int],custom_days:int=0): await subscription(i,member,duration,custom_days,True)
@bot.tree.command(name='حذف-اشتراك',description='حذف جميع اشتراكات الشخص دون سحب الرتبة')
@app_commands.default_permissions(administrator=True)
async def delsub(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 db.execute('DELETE FROM subs WHERE g=? AND u=?',(i.guild_id,member.id)); db.commit(); await reply(i,'تم حذف الاشتراكات دون سحب الرتبة.')
@bot.tree.command(name='اضافة-عميل',description='منح رتبة العميل الدائمة فقط')
@app_commands.default_permissions(administrator=True)
async def addcustomer(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 await i.response.defer(ephemeral=True)
 if await grant(i,member): await reply(i,'تم منح الرتبة.')
@bot.tree.command(name='تقييم',description='تقييم المتجر')
async def review(i:discord.Interaction):
 if not customer(i): return await reply(i,'التقييم للعملاء فقط.')
 await i.response.send_message('اختر مدة المنتج:',view=DurationView(),ephemeral=True)
@bot.tree.command(name='تحقق-اشتراك',description='عرض اشتراكات عضو للإدارة فقط')
@app_commands.default_permissions(administrator=True)
async def checksub(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 rows=db.execute('SELECT ends FROM subs WHERE g=? AND u=? ORDER BY ends DESC LIMIT 15',(i.guild_id,member.id)).fetchall()
 now=int(time.time()); lines=[f"{'نشط' if end>now else 'منتهي'} • <t:{end}:F> • <t:{end}:R>" for (end,) in rows]
 role=i.guild.get_role(int(get(i.guild_id,'customer','0')))
 await i.response.send_message(embed=emb('اشتراكات العضو',member.mention+'\nرتبة العميل: '+('نعم' if role and role in member.roles else 'لا')+'\n'+('\n'.join(lines) or 'لا يوجد اشتراك.')),ephemeral=True)
@bot.tree.error
async def error(i,e):
 print(repr(e)); await reply(i,'تعذر تنفيذ الأمر. تحقق من صلاحيات البوت والإعدادات.')
bot.run(os.environ['DISCORD_TOKEN'])
