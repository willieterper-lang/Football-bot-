import requests, math, time, threading, os
from datetime import date, timedelta, datetime
import telebot

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
API_FOOTBALL_KEY = os.environ.get("API_FOOTBALL_KEY")
MY_CHAT_ID = int(os.environ.get("MY_CHAT_ID", "0"))

bot = telebot.TeleBot(TELEGRAM_TOKEN)

def poisson(lam, k):
    return (lam**k * math.exp(-lam)) / math.factorial(k)

def predict():
    home_exp = 1.45; away_exp = 1.15
    hw = dr = aw = 0; best = (0,0,0)
    for h in range(6):
        for a in range(6):
            p = poisson(home_exp, h) * poisson(away_exp, a)
            if h > a: hw += p
            elif h == a: dr += p
            else: aw += p
            if p > best[2]: best = (h,a,p)
    return hw, dr, aw, best, home_exp + away_exp

def get_fixtures(day):
    url = f"https://v3.football.api-sports.io/fixtures?date={day}"
    headers = {"x-apisports-key": API_FOOTBALL_KEY}
    res = requests.get(url, headers=headers).json()
    return res.get('response', [])

def get_todays():
    all_games=[]; high=[]
    for g in get_fixtures(date.today().isoformat())[:30]:
        home=g['teams']['home']['name']; away=g['teams']['away']['name']
        league=g['league']['name']; country=g['league']['country']
        time_str=g['fixture']['date'][11:16]
        hw,dr,aw,score,total = predict()
        probs={"HOME":hw,"DRAW":dr,"AWAY":aw}
        pick=max(probs, key=probs.get); conf=probs[pick]*100
        pick_text=home if pick=="HOME" else away if pick=="AWAY" else "DRAW"
        over="Over 2.5" if total>2.45 else "Under 2.5"
        item={"league":f"{country} - {league}","match":f"{home} vs {away}","time":time_str,"pick_text":pick_text,"confidence":round(conf,1),"score":f"{score[0]}-{score[1]}","over":over}
        all_games.append(item)
        if conf>=40: high.append(item)
    return all_games, high

def get_results():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    games = get_fixtures(yesterday)
    msg = f"📊 AUTO RESULTS - Yesterday {yesterday}\n\n"
    correct=0; total=0
    for g in games[:30]:
        if g['fixture']['status']['short'] != 'FT': continue
        home=g['teams']['home']['name']; away=g['teams']['away']['name']
        hg=g['goals']['home']; ag=g['goals']['away']
        if hg is None: continue
        hw,dr,aw,score,total_pred = predict()
        probs={"HOME":hw,"DRAW":dr,"AWAY":aw}
        pick=max(probs, key=probs.get)
        actual="HOME" if hg>ag else "DRAW" if hg==ag else "AWAY"
        is_correct="✅" if pick==actual else "❌"
        if pick==actual: correct+=1
        total+=1
        pick_text=home if pick=="HOME" else away if pick=="AWAY" else "DRAW"
        msg+=f"{is_correct} {home} {hg}-{ag} {away}\nPredicted: {pick_text}\n\n"
    if total>0: msg+=f"🏆 WIN RATE: {correct}/{total} = {round(correct/total*100)}%"
    else: msg+="No finished games yesterday."
    return msg

def format_games(games, title):
    if not games: return f"{title}\n\nNo games found."
    msg=f"{title}\n\n"
    for g in games:
        msg+=f"🏆 {g['league']} | {g['time']}\n{g['match']}\n👉 {g['pick_text']} ({g['confidence']}%) | Score {g['score']} | {g['over']}\n\n"
    return msg

def send_parts(chat_id, text):
    while len(text)>4000:
        cut=text[:4000].rfind("\n\n")
        if cut==-1: cut=4000
        bot.send_message(chat_id, text[:cut]); text=text[cut:]; time.sleep(1)
    if text: bot.send_message(chat_id, text)

def auto_sender():
    sent_730=False; sent_800=False
    while True:
        now = datetime.now()
        hhmm = now.strftime("%H:%M")
        if MY_CHAT_ID != 0:
            if hhmm=="07:30" and not sent_730:
                try: send_parts(MY_CHAT_ID, get_results())
                except: pass
                sent_730=True
            if hhmm=="08:00" and not sent_800:
                try:
                    _, high = get_todays()
                    send_parts(MY_CHAT_ID, format_games(high, f"⏰ GOOD MORNING! 🔥 HIGH CONFIDENCE - {date.today()}"))
                except: pass
                sent_800=True
            if hhmm not in ["07:30","08:00"]:
                sent_730=False; sent_800=False
        time.sleep(30)

@bot.message_handler(commands=['start','today','all','results','id'])
def handle(message):
    cmd = message.text.split()[0]
    if cmd=='/start':
        bot.reply_to(message, f"⚽ Cloud Bot ON!\n/today\n/all\n/results")
    elif cmd=='/id':
        bot.reply_to(message, f"Your ID: {message.chat.id}")
    elif cmd=='/today':
        bot.send_message(message.chat.id, "⏳ Analysing...")
        _, high = get_todays()
        send_parts(message.chat.id, format_games(high, f"🔥 HIGH CONFIDENCE - {date.today()}"))
    elif cmd=='/all':
        bot.send_message(message.chat.id, "⏳ Analysing ALL...")
        all_games,_ = get_todays()
        send_parts(message.chat.id, format_games(all_games, f"⚽ ALL GAMES - {date.today()}"))
    elif cmd=='/results':
        bot.send_message(message.chat.id, "⏳ Checking results...")
        send_parts(message.chat.id, get_results())

threading.Thread(target=auto_sender, daemon=True).start()
print("Cloud Bot running...")
bot.infinity_polling()
