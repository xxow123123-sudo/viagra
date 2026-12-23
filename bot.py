import os, sqlite3, json, time, asyncio
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
load_dotenv()
db=sqlite3.connect('store.db'); db.row_factory=sqlite3.Row
db.executescript('''CREATE TABLE IF NOT EXISTS settings(g INTEGER,k TEXT,v TEXT,PRIMARY KEY(g,k)); CREATE TABLE IF NOT EXISTS sections(g INTEGER,n TEXT,d TEXT,c INTEGER,PRIMARY KEY(g,n)); CREATE TABLE IF NOT EXISTS tickets(c INTEGER PRIMARY KEY,g INTEGER,u INTEGER,n TEXT,sold INTEGER DEFAULT 0,closed INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS subs(id INTEGER PRIMARY KEY,g INTEGER,u INTEGER,ends INTEGER);''')
def get(g,k,default=''):
 r=db.execute('SELECT v FROM settings WHERE g=? AND k=?',(g,k)).fetchone(); return r[0] if r else default
def put(g,k,v):
 db.execute('INSERT OR REPLACE INTO settings VALUES(?,?,?)',(g,k,str(v))); db.commit()
def ticket(i): return db.execute('SELECT * FROM tickets WHERE c=? AND closed=0',(i.channel_id,)).fetchone()
def staff(i): return i.user.guild_permissions.manage_channels or i.user.guild_permissions.administrator or any(r.id==int(get(i.guild_id,'staff','0')) for r in i.user.roles)
def embed(i,title,description): return discord.Embed(title=title,description=description,color=0x368fff).set_footer(text=get(i.guild_id,'brand','VIAGRA STORE'))
async def private(i,s): await i.response.send_message(s,ephemeral=True)
async def open_ticket(i,name):
 g=i.guild; row=db.execute('SELECT * FROM sections WHERE g=? AND n=?',(g.id,name)).fetchone()
 if not row: return await private(i,'القسم غير موجود.')
 old=db.execute('SELECT c FROM tickets WHERE g=? AND u=? AND n=? AND closed=0',(g.id,i.user.id,name)).fetchone()
 if old and g.get_channel(old[0]): return await private(i,f'لديك تذكرة بالفعل: <#{old[0]}>')
 cat=g.get_channel(row['c']); role=g.get_role(int(get(g.id,'staff','0')))
 if not isinstance(cat,discord.CategoryChannel) or not role: return await private(i,'يرجى ضبط الكاتوقري ورتبة الإدارة.')
 await i.response.defer(ephemeral=True)
 perms={g.default_role:discord.PermissionOverwrite(view_channel=False),i.user:discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True),role:discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True),g.me:discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)}
 ch=await g.create_text_channel(f'ticket-{i.user.id}',category=cat,overwrites=perms)
 db.execute('INSERT INTO tickets(c,g,u,n) VALUES(?,?,?,?)',(ch.id,g.id,i.user.id,name)); db.commit()
 await ch.send(i.user.mention,embed=embed(i,name,'مرحباً بك، يرجى توضيح طلبك.'),view=TicketView()); await i.followup.send(f'تم فتح التذكرة: {ch.mention}',ephemeral=True)
class SectionSelect(discord.ui.Select):
 def __init__(self,g):
  rows=db.execute('SELECT * FROM sections WHERE g=? ORDER BY n',(g,)).fetchall(); super().__init__(placeholder='اختر القسم المناسب',custom_id='store:section',options=[discord.SelectOption(label=r['n'],description=r['d'],value=r['n']) for r in rows] or [discord.SelectOption(label='لا توجد أقسام',value='none')])
 async def callback(self,i): await open_ticket(i,self.values[0])
class Panel(discord.ui.View):
 def __init__(self,g): super().__init__(timeout=None); self.add_item(SectionSelect(g))
class Customer(discord.ui.View):
 def __init__(self): super().__init__(timeout=None)
 @discord.ui.button(label='اشتراكي',emoji='⏳',custom_id='store:sub')
 async def sub(self,i,b):
  rows=db.execute('SELECT ends FROM subs WHERE g=? AND u=? ORDER BY ends DESC',(i.guild_id,i.user.id)).fetchall(); now=int(time.time()); s='\n'.join(f'اشتراك {j+1}: '+(f'ينتهي <t:{r[0]}:R> • <t:{r[0]}:F>' if r[0]>now else 'منتهي') for j,r in enumerate(rows)); await private(i,s or 'لا يوجد لديك اشتراك مسجل.')
 @discord.ui.button(label='تجديد الاشتراك',emoji='🔄',custom_id='store:renew')
 async def renew(self,i,b): await open_ticket(i,get(i.guild_id,'purchase','شراء منتج'))
 @discord.ui.button(label='قائمة الأسعار',emoji='🛒',custom_id='store:prices')
 async def prices(self,i,b): await private(i,get(i.guild_id,'prices','لم تحدد الأسعار بعد.'))
 @discord.ui.button(label='القوانين',emoji='📜',custom_id='store:rules')
 async def rules(self,i,b): await private(i,get(i.guild_id,'rules','لم تحدد القوانين بعد.'))
class Review(discord.ui.Modal,title='تقييم الخدمة'):
 stars=discord.ui.TextInput(label='عدد النجوم (1–5)',max_length=1); feedback=discord.ui.TextInput(label='رأيك',style=discord.TextStyle.paragraph,max_length=1000)
 async def on_submit(self,i):
  t=ticket(i)
  if not t or not t['sold'] or t['u']!=i.user.id: return await private(i,'غير مسموح.')
  if str(self.stars) not in '12345' or not str(self.stars): return await private(i,'اختر من 1 إلى 5.')
  ch=i.guild.get_channel(int(get(i.guild_id,'reviews','0')))
  if not ch: return await private(i,'لم يحدد روم التقييمات.')
  e=embed(i,'New Customer Review','⭐'*int(str(self.stars))+'\n\n'+str(self.feedback)); e.set_author(name=str(i.user),icon_url=i.user.display_avatar.url); e.add_field(name='Customer',value=i.user.mention); e.timestamp=discord.utils.utcnow(); await ch.send(embed=e,allowed_mentions=discord.AllowedMentions.none()); await private(i,'تم إرسال تقييمك.')
class TicketView(discord.ui.View):
 def __init__(self): super().__init__(timeout=None)
 @discord.ui.button(label='تقييم الخدمة',emoji='⭐',custom_id='store:review')
 async def review(self,i,b):
  t=ticket(i)
  if not t or not t['sold'] or t['u']!=i.user.id: return await private(i,'التقييم لصاحب التذكرة بعد تأكيد الشراء.')
  await i.response.send_modal(Review())
 @discord.ui.button(label='إغلاق',style=discord.ButtonStyle.danger,custom_id='store:close')
 async def close(self,i,b):
  t=ticket(i)
  if not t or not staff(i): return await private(i,'للإدارة فقط.')
  await i.response.defer(ephemeral=True); member=i.guild.get_member(t['u']);
  if member: await i.channel.set_permissions(member,view_channel=False)
  db.execute('UPDATE tickets SET closed=1 WHERE c=?',(i.channel_id,)); db.commit(); await i.followup.send('تم إغلاق التذكرة وحفظها.',ephemeral=True)
class Sale(discord.ui.View):
 def __init__(self,owner): super().__init__(timeout=120); self.owner=owner
 @discord.ui.select(placeholder='مدة الاشتراك',options=[discord.SelectOption(label=x,value=y) for x,y in [('بدون اشتراك','0'),('يوم واحد','1'),('7 أيام','7'),('30 يوم','30')]])
 async def choose(self,i,s):
  if i.user.id!=self.owner or not staff(i): return await private(i,'غير مسموح.')
  await i.response.edit_message(content=f'تأكيد المدة: {s.values[0]} يوم',view=Confirm(self.owner,int(s.values[0])))
class Confirm(discord.ui.View):
 def __init__(self,owner,days): super().__init__(timeout=120); self.owner=owner; self.days=days
 @discord.ui.button(label='تأكيد البيع',style=discord.ButtonStyle.success)
 async def confirm(self,i,b):
  if i.user.id!=self.owner or not staff(i): return await private(i,'غير مسموح.')
  t=ticket(i); role=i.guild.get_role(int(get(i.guild_id,'customer','0')))
  if not t or not role: return await private(i,'تحقق من التذكرة ورتبة العملاء.')
  await i.response.defer(ephemeral=True); member=await i.guild.fetch_member(t['u']); await member.add_roles(role,reason='Confirmed sale')
  if self.days: db.execute('INSERT INTO subs(g,u,ends) VALUES(?,?,?)',(i.guild_id,member.id,int(time.time())+self.days*86400))
  db.execute('UPDATE tickets SET sold=1 WHERE c=?',(i.channel_id,)); db.commit(); self.stop(); await i.edit_original_response(content='تم تأكيد البيع.',view=None); await i.channel.send(embed=embed(i,'Purchase Successful',f'{member.mention}\n'+(f'مدة الاشتراك: {self.days} يوم' if self.days else 'منتج عادي')),view=TicketView())
class Bot(commands.Bot):
 async def setup_hook(self):
  self.add_view(Customer()); self.add_view(TicketView())
  for r in db.execute('SELECT DISTINCT g FROM sections'): self.add_view(Panel(r[0]))
  guild=os.getenv('GUILD_ID');
  if guild: obj=discord.Object(id=int(guild)); self.tree.copy_global_to(guild=obj); await self.tree.sync(guild=obj)
  else: await self.tree.sync()
bot=Bot(command_prefix='!',intents=discord.Intents.default())
@bot.tree.command(description='إعداد المتجر')
@app_commands.default_permissions(administrator=True)
async def setup(i:discord.Interaction,customer:discord.Role,staff_role:discord.Role,reviews:discord.TextChannel,purchase_section:str='شراء منتج',brand:str='VIAGRA STORE'):
 if not i.user.guild_permissions.administrator: return await private(i,'للإدارة فقط.')
 for k,v in [('customer',customer.id),('staff',staff_role.id),('reviews',reviews.id),('purchase',purchase_section),('brand',brand)]: put(i.guild_id,k,v)
 await private(i,'تم حفظ الإعدادات.')
@bot.tree.command(description='إضافة أو تعديل قسم')
@app_commands.default_permissions(administrator=True)
async def section(i:discord.Interaction,name:str,description:str,category:discord.CategoryChannel):
 if not i.user.guild_permissions.administrator: return await private(i,'للإدارة فقط.')
 if len(name)>100 or len(description)>100: return await private(i,'الحد 100 حرف.')
 if db.execute('SELECT COUNT(*) FROM sections WHERE g=?',(i.guild_id,)).fetchone()[0]>=25 and not db.execute('SELECT 1 FROM sections WHERE g=? AND n=?',(i.guild_id,name)).fetchone(): return await private(i,'الحد 25 قسماً.')
 db.execute('INSERT OR REPLACE INTO sections VALUES(?,?,?,?)',(i.guild_id,name,description,category.id)); db.commit(); await private(i,'تم حفظ القسم. أعد نشر اللوحة.')
@bot.tree.command(description='تعديل الأسعار أو القوانين')
@app_commands.default_permissions(administrator=True)
@app_commands.choices(kind=[app_commands.Choice(name='الأسعار',value='prices'),app_commands.Choice(name='القوانين',value='rules')])
async def content(i:discord.Interaction,kind:app_commands.Choice[str],value:str):
 if not i.user.guild_permissions.administrator: return await private(i,'للإدارة فقط.')
 put(i.guild_id,kind.value,value.replace('\\n','\n')); await private(i,'تم الحفظ.')
@bot.tree.command(description='نشر لوحة التذاكر')
@app_commands.default_permissions(administrator=True)
async def ticket_panel(i:discord.Interaction):
 if not i.user.guild_permissions.administrator: return await private(i,'للإدارة فقط.')
 await i.channel.send(embed=embed(i,'Ticket System','اختر القسم المناسب لفتح تذكرة.'),view=Panel(i.guild_id)); await private(i,'تم النشر.')
@bot.tree.command(description='نشر لوحة العملاء')
@app_commands.default_permissions(administrator=True)
async def customer_panel(i:discord.Interaction):
 if not i.user.guild_permissions.administrator: return await private(i,'للإدارة فقط.')
 await i.channel.send(embed=embed(i,'Customer Panel','مرحباً بك في لوحة العملاء.'),view=Customer()); await private(i,'تم النشر.')
@bot.tree.command(description='تأكيد عملية شراء داخل التذكرة')
async def sale(i:discord.Interaction):
 if not staff(i) or not ticket(i): return await private(i,'الأمر للإدارة داخل التذكرة فقط.')
 await i.response.send_message('اختر مدة الاشتراك:',view=Sale(i.user.id),ephemeral=True)
bot.run(os.environ['DISCORD_TOKEN'])
