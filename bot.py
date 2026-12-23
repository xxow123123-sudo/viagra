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
db.execute('CREATE TABLE IF NOT EXISTS codes(g INTEGER,u INTEGER,code TEXT,created INTEGER,PRIMARY KEY(g,code))'); db.commit()
if 'days' not in [r[1] for r in db.execute('PRAGMA table_info(codes)')]:
 db.execute('ALTER TABLE codes ADD COLUMN days INTEGER'); db.commit()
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
   await i.response.send_message(embed=emb('اشتراكي',('\n'.join(lines) or 'لا يوجد لديك اشتراك مسجل.') + code_text(i.guild_id,i.user.id)),ephemeral=True)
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
  self.add_view(ReviewButton()); self.add_view(PurchaseView())
  guild=os.getenv('GUILD_ID');
  if guild:
   g=discord.Object(id=int(guild)); self.tree.copy_global_to(guild=g); await self.tree.sync(guild=g)
  else: await self.tree.sync()
  for (g,c,m) in [(g,int(get(g,'panel_channel','0')),int(get(g,'panel_message','0'))) for (g,) in db.execute('SELECT DISTINCT g FROM settings').fetchall()]:
   if m: self.add_view(Panel(g),message_id=m)
intents=discord.Intents.default(); intents.message_content=False
bot=Bot(command_prefix='!',intents=intents)
async def setup(i:discord.Interaction,customer_role:discord.Role,reviews:discord.TextChannel,panel_image:discord.Attachment=None,review_image:discord.Attachment=None):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 put(i.guild_id,'customer',customer_role.id); put(i.guild_id,'reviews',reviews.id)
 for k,a in [('panel_image',panel_image),('review_image',review_image)]:
  if a:
   if not a.content_type or not a.content_type.startswith('image/'): return await reply(i,'اختر صورة.')
   path=BASE/f'{k}-{i.guild_id}.png'; await a.save(path); put(i.guild_id,k,str(path))
 await reply(i,'تم حفظ الإعدادات.')
async def publish(i):
 g=i.guild_id; url=get(g,'panel_image',str(BASE/'panel.webp')); e=emb(); kwargs={}
 if url.startswith('https://'): e.set_image(url=url)
 else:
  path=Path(url); e.set_image(url='attachment://'+path.name); kwargs['file']=discord.File(path)
 msg=await i.channel.send(embed=e,view=Panel(g),**kwargs); put(g,'panel_channel',msg.channel.id); put(g,'panel_message',msg.id)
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
async def addmenu(i:discord.Interaction,name:str,description:str,emoji:str,content:str): await save_menu(i,name,description,emoji,content,False)
async def editmenu(i:discord.Interaction,name:str,description:str,emoji:str,content:str): await save_menu(i,name,description,emoji,content,True)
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
async def addsub(i:discord.Interaction,member:discord.Member,duration:app_commands.Choice[int],custom_days:int=0): await subscription(i,member,duration,custom_days,False)
async def extendsub(i:discord.Interaction,member:discord.Member,duration:app_commands.Choice[int],custom_days:int=0): await subscription(i,member,duration,custom_days,True)
async def delsub(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 db.execute('DELETE FROM subs WHERE g=? AND u=?',(i.guild_id,member.id)); db.commit(); await reply(i,'تم حذف الاشتراكات دون سحب الرتبة.')
async def addcustomer(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 await i.response.defer(ephemeral=True)
 if await grant(i,member): await reply(i,'تم منح الرتبة.')
async def review(i:discord.Interaction):
 if not customer(i): return await reply(i,'التقييم للعملاء فقط.')
 await i.response.send_message('اختر مدة المنتج:',view=DurationView(),ephemeral=True)
async def checksub(i:discord.Interaction,member:discord.Member):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 rows=db.execute('SELECT ends FROM subs WHERE g=? AND u=? ORDER BY ends DESC LIMIT 15',(i.guild_id,member.id)).fetchall()
 now=int(time.time()); lines=[f"{'نشط' if end>now else 'منتهي'} • <t:{end}:F> • <t:{end}:R>" for (end,) in rows]
 role=i.guild.get_role(int(get(i.guild_id,'customer','0')))
 await i.response.send_message(embed=emb('اشتراكات العضو',member.mention+'\nرتبة العميل: '+('نعم' if role and role in member.roles else 'لا')+'\n'+('\n'.join(lines) or 'لا يوجد اشتراك.')),ephemeral=True)
@bot.tree.error
async def error(i,e):
 print(repr(e)); await reply(i,'تعذر تنفيذ الأمر. تحقق من صلاحيات البوت والإعدادات.')


def code_text(g,u):
 rows=db.execute('SELECT code,days FROM codes WHERE g=? AND u=? ORDER BY created DESC',(g,u)).fetchall()
 return '\n\nالأكواد:\n'+('\n'.join('`'+discord.utils.escape_markdown(c)+'` — '+{1:'يوم',7:'أسبوع',30:'شهر'}.get(d,'مدة غير مسجلة') for c,d in rows[:15]) or 'لا توجد أكواد.')
class CodeModal(discord.ui.Modal,title='إضافة الكود'):
 def __init__(self,days):
  super().__init__(); self.days=days
 code=discord.ui.TextInput(label='رمز المنتج',max_length=150)
 async def on_submit(self,i):
  if not customer(i): return await reply(i,'للعملاء فقط.')
  c=str(self.code).strip()
  if not c or any(x in c for x in ('`','\n','\r')): return await reply(i,'رمز غير صالح.')
  ch=i.guild.get_channel(int(get(i.guild_id,'product_logs','0')))
  if not ch: return await reply(i,'لم يتم تحديد روم اللوق.')
  try:
   db.execute('INSERT INTO codes(g,u,code,created,days) VALUES(?,?,?,?,?)',(i.guild_id,i.user.id,c,int(time.time()),self.days)); db.commit()
  except sqlite3.IntegrityError: return await reply(i,'الكود مسجل مسبقاً.')
  await i.response.defer(ephemeral=True)
  try: await ch.send(embed=emb('Product Logs',f'العميل: {i.user.mention}\nالكود: ****{c[-4:] if len(c)>4 else ""}\nالمدة: {self.days} يوم\nتم تسجيل الكود'),allowed_mentions=discord.AllowedMentions.none())
  except discord.HTTPException: return await reply(i,'تم حفظ الكود لكن تعذر إرسال اللوق. أبلغ الإدارة.')
  await reply(i,'تم تسجيل الكود.')
class CodeDuration(discord.ui.View):
 def __init__(self): super().__init__(timeout=180)
 @discord.ui.select(placeholder='اختر مدة المنتج',options=[discord.SelectOption(label=n,value=str(d)) for n,d in [('يوم',1),('أسبوع',7),('شهر',30)]])
 async def choose(self,i,select):
  if not customer(i): return await reply(i,'للعملاء فقط.')
  await i.response.send_modal(CodeModal(int(select.values[0])))
class PurchaseView(discord.ui.View):
 def __init__(self): super().__init__(timeout=None)
 async def allowed(self,i):
  return customer(i) and (not i.message.embeds or i.message.embeds[0].footer.text in (None,'VIAGRA STORE',str(i.user.id)))
 @discord.ui.button(label='إضافة الكود',style=discord.ButtonStyle.primary,custom_id='v4:code')
 async def code(self,i,b):
  if not await self.allowed(i): return await reply(i,'هذه الرسالة ليست لك.')
  await i.response.send_message('اختر مدة المنتج:',view=CodeDuration(),ephemeral=True)
 @discord.ui.button(label='التقييم',style=discord.ButtonStyle.success,custom_id='v4:review')
 async def review(self,i,b):
  if not await self.allowed(i): return await reply(i,'هذه الرسالة ليست لك.')
  await i.response.send_message('اختر مدة المنتج:',view=DurationView(),ephemeral=True)
class Fields(discord.ui.Modal):
 def __init__(self,action,member=None):
  super().__init__(title=action); self.action=action; self.member=member
  labels={'اضافة اشتراك':['المدة بالأيام'], 'تمديد اشتراك':['المدة بالأيام'], 'حذف كود':['الكود'], 'إضافة قسم':['الاسم','الوصف','الإيموجي','المحتوى'], 'تعديل قسم':['الاسم الحالي','الوصف','الإيموجي','المحتوى'], 'حذف قسم':['الاسم'], 'الإعدادات':['ID رتبة العملاء','ID روم التقييمات','ID روم اللوق','رابط صورة اللوحة (اختياري)','رابط صورة التقييم (اختياري)']}[action]
  for j,l in enumerate(labels): self.add_item(discord.ui.TextInput(label=l,required=j==0 or (action=='الإعدادات' and j<3) or (action in ('إضافة قسم','تعديل قسم') and j==3),max_length=1900 if l=='المحتوى' else 500,style=discord.TextStyle.paragraph if l=='المحتوى' else discord.TextStyle.short))
 async def on_submit(self,i):
  if not admin(i): return await reply(i,'للإدارة فقط.')
  a=self.action; v=[str(x) for x in self.children]; g=i.guild_id
  if a in ('اضافة اشتراك','تمديد اشتراك'):
   try: days=int(v[0])
   except ValueError: return await reply(i,'أدخل عدد الأيام.')
   return await subscription(i,self.member,app_commands.Choice(name='مدة',value=days),0,a=='تمديد اشتراك')
  if a=='حذف كود':
   db.execute('DELETE FROM codes WHERE g=? AND u=? AND code=?',(g,self.member.id,v[0])); db.commit(); return await reply(i,'تم تنفيذ الحذف.')
  if a in ('إضافة قسم','تعديل قسم'): return await save_menu(i,*v,a=='تعديل قسم')
  if a=='حذف قسم': return await delmenu(i,v[0])
  try: role,rev,log=map(int,v[:3])
  except ValueError: return await reply(i,'أدخل المعرفات الرقمية.')
  if not i.guild.get_role(role) or not isinstance(i.guild.get_channel(rev),discord.TextChannel) or not isinstance(i.guild.get_channel(log),discord.TextChannel): return await reply(i,'تحقق من المعرفات.')
  if any(x and not x.startswith('https://') for x in v[3:]): return await reply(i,'روابط الصور يجب أن تبدأ بـ https://')
  for k,x in zip(('customer','reviews','product_logs','panel_image','review_image'),[role,rev,log,*v[3:]]):
   if x: put(g,k,x)
  await reply(i,'تم حفظ الإعدادات.')
class MemberPick(discord.ui.View):
 def __init__(self,action): super().__init__(timeout=180); self.action=action
 @discord.ui.select(cls=discord.ui.UserSelect,placeholder='اختر العضو')
 async def choose(self,i,select):
  if not admin(i): return await reply(i,'للإدارة فقط.')
  m=select.values[0]; a=self.action
  if not isinstance(m,discord.Member): return await reply(i,'اختر عضواً في السيرفر.')
  if a in ('اضافة اشتراك','تمديد اشتراك','حذف كود'): return await i.response.send_modal(Fields(a,m))
  if a=='حذف اشتراك': return await delsub(i,m)
  if a=='إضافة عميل': return await addcustomer(i,m)
  if a=='التحقق من اشتراك':
   rows=db.execute('SELECT ends FROM subs WHERE g=? AND u=? ORDER BY ends DESC LIMIT 15',(i.guild_id,m.id)).fetchall()
   lines=[f"{'نشط' if end>time.time() else 'منتهي'} • <t:{end}:F> • <t:{end}:R>" for (end,) in rows]
   return await i.response.send_message(embed=emb('اشتراكات العضو',m.mention+'\n'+('\n'.join(lines) or 'لا يوجد اشتراك.')+code_text(i.guild_id,m.id)),ephemeral=True)
  await i.response.defer(ephemeral=True)
  if not await grant(i,m): return
  e=emb('VIAGRA | Purchase Completed','شكراً لشرائك من متجرنا.'); e.set_footer(text=str(m.id))
  await i.channel.send(m.mention,embed=e,view=PurchaseView(),allowed_mentions=discord.AllowedMentions(users=[m])); await reply(i,'تم إرسال رسالة التسليم.')
class AdminView(discord.ui.View):
 def __init__(self): super().__init__(timeout=180)
 @discord.ui.select(placeholder='اختر العملية',options=[discord.SelectOption(label=x) for x in ['اضافة اشتراك','تمديد اشتراك','حذف اشتراك','التحقق من اشتراك','إضافة عميل','تسليم المنتج','حذف كود','إضافة قسم','تعديل قسم','حذف قسم','الإعدادات']])
 async def choose(self,i,select):
  if not admin(i): return await reply(i,'للإدارة فقط.')
  a=select.values[0]
  if a in ('إضافة قسم','تعديل قسم','حذف قسم','الإعدادات'): return await i.response.send_modal(Fields(a))
  await i.response.send_message('اختر العضو:',view=MemberPick(a),ephemeral=True)
@bot.tree.command(name='ادارة',description='لوحة إدارة المتجر')
@app_commands.default_permissions(administrator=True)
async def manage(i:discord.Interaction):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 await i.response.send_message(embed=emb('VIAGRA | الإدارة','اختر العملية المطلوبة'),view=AdminView(),ephemeral=True)
@bot.tree.command(name='تسليم',description='نشر زري تسجيل الكود والتقييم')
@app_commands.default_permissions(administrator=True)
async def deliver(i:discord.Interaction):
 if not admin(i): return await reply(i,'للإدارة فقط.')
 e=emb('VIAGRA | Purchase Completed','شكراً لشرائك من متجرنا.'); e.set_footer(text='VIAGRA STORE')
 await i.response.send_message(embed=e,view=PurchaseView())
@bot.tree.command(name='تقييم',description='نشر زر التقييم')
async def review_panel(i:discord.Interaction):
 if not (admin(i) or customer(i)): return await reply(i,'للعملاء والإدارة فقط.')
 await i.response.send_message('شاركنا تجربتك مع المتجر.',view=ReviewButton())
bot.run(os.environ['DISCORD_TOKEN'])
