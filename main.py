from __future__ import annotations
import discord
from discord.ext import commands, tasks
import datetime
import pytz
import os
import json
import asyncio
import websockets
import requests
from typing import cast, Union
from flask import Flask
from threading import Thread
from gtts import gTTS
from typing import TypeGuard

app = Flask('')

MARKET_TIMEZONE = pytz.timezone('America/New_York')

# Voice Channel Automation Times (ET)
JOIN_TIME = datetime.time(9, 25)  # 9:25 AM ET
LEAVE_TIME = datetime.time(16, 10) # 4:10 PM ET

# ID of the specific Voice Channel where the bot will operate
# !!! REPLACE WITH YOUR ACTUAL VOICE CHANNEL ID !!!
TRADING_VOICE_CHANNEL_ID = 1454969308278161462

# A simple route for Replit to ping and check if the server is alive
@app.route('/')
def home():
    return "MarketGuard Bot is Alive!"


def run_server():
    # Replit provides the PORT environment variable; we must use it.
    # We must also bind to '0.0.0.0' for external access.
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)


def keep_alive():
    # Start the web server in a separate thread so the main thread
    # can run the Discord bot
    server = Thread(target=run_server)
    server.start()


intents = discord.Intents.default()
# If you are reading the content of messages:
intents.message_content = True
# If you are listing or interacting with members:
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

BOT_TOKEN = os.getenv('DISCORD_BOT_TOKEN')
FINANCIAL_API_KEY = os.getenv("FINANCIAL_API_KEY")

MARKET_CHANNELS = {
    'PRE_MARKET': 1454593590058811554,
    'REGULAR_TRADING': 1454593446772867316,
    'AFTER_MARKET': 1454593758652928041,
    'OVERNIGHT': 1455409099490590892,
    'WEEKEND': 1454620355132915813
}

PRE_MOVERS_CHANNEL_ID = 1455369893036687463
AFTER_MOVERS_CHANNEL_ID = 1454963461829431479

FINNHUB_REST_URL = "https://finnhub.io/api/v1"
FINNHUB_REPORT_LIMIT = 10

FINNHUB_API_KEY = "d59lm21r01qgqlm11sp0d59lm21r01qgqlm11spg"
FINNHUB_WS_URL = f"wss://ws.finnhub.io?token={FINNHUB_API_KEY}"

LIVE_ALERTS_CHANNEL_ID = 1454593446772867316

BREAKOUT_CHANNEL_ID = 1454963192810963213

UNUSUAL_VOLUME_CHANNEL_ID = 1454963374143049870

VOLATILITY_CHANNEL_ID = 1454963010345898007

HALTS_CHANNEL_ID = 1454963010345898007
# -------------------------------------

#
PERCENT_CHANGE_THRESHOLD = 1.0
HIGH_VOLATILITY_THRESHOLD = 3.0
VOLUME_THRESHOLD_FACTOR = 2.0

MONITORED_SYMBOLS = [
    "AAPL",
    "MSFT",
    "AMZN",
    "NVDA",
    "GOOGL",
    "META",
    "TSLA",
    "AMD",
    "MU",
    "INTC",
    "ORCL",
    "AVGO",
    "CRM",
    "ADBE",
    "PANW",
    "CSCO",
    "QCOM",
    "TXN",
    "LRCX",
    "SPY",
    "QQQ",
    "IWM",
    "DIA",
    "PLTR",
    "HOOD",
    "GME",
    "SPY",
    "NIO",
    "RIVN",
    "LCID",
    "UBER",
    "AFRM",
    "DASH",
    "COIN",
    "MSTR",
    "JPM",
    "BAC",
    "WFC",
    "V",
    "MA",
    "PYPL",
    "WMT",
    "COST",
    "HD",
    "NKE",
    "DIS",
    "NFLX",
    "PFE",
    "JNJ",
    "UNH",
    "XOM",
    "CVX",
]

last_prices: dict[str, Union[float, None]] = {
    symbol: None
    for symbol in MONITORED_SYMBOLS
}

breakout_thresholds = {}
reported_breakouts = {}
average_daily_volume = {}
reported_volume_today = {}

CURRENT_HALTS: dict[str, dict] = {}

MARKET_TIMEZONE = pytz.timezone('America/New_York')
DAILY_PURGE_TIME = datetime.time(0, 0)
OVERNIGHT_PURGE_TIME = datetime.time(4, 0)
WEEKEND_PURGE_TIME = datetime.time(4, 0)
MIDNIGHT_PURGE_CHANNELS = [
    MARKET_CHANNELS['PRE_MARKET'], MARKET_CHANNELS['REGULAR_TRADING'],
    MARKET_CHANNELS['AFTER_MARKET']
]
OVERNIGHT_PURGE_CHANNEL = MARKET_CHANNELS['OVERNIGHT']
WEEKEND_PURGE_CHANNEL = MARKET_CHANNELS['WEEKEND']

intents = discord.Intents.default()
intents.message_content = True
intents.messages = True
bot = commands.Bot(command_prefix='!', intents=intents)



# --- New Voice & Stock Logic ---

@bot.command(name='join')
async def join_voice(ctx):
    """Joins the voice channel of the user who issued the command."""
    if ctx.author.voice:
        channel = ctx.author.voice.channel
        await channel.connect()
        await ctx.send(f"🎙️ Joined **{channel.name}** for stock updates.")
    else:
        await ctx.send("❌ You must be in a voice channel first!")

@bot.command(name='leave')
async def leave_voice(ctx):
    """Disconnects the bot from the voice channel."""
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("👋 Left the voice channel.")
    else:
        await ctx.send("I'm not in a voice channel.")

@bot.command(name='alert')
async def stock_voice_alert(ctx, ticker: str):
    """Fetches stock price and reads it aloud in the voice channel."""
    if not ctx.voice_client:
        await ctx.send("❌ I need to be in a voice channel! Use `!join` first.")
        return

    try:
        # Fetch real-time data using yfinance
        stock = yf.Ticker(ticker)
        price = stock.fast_info['last_price']
        
        # Create the analysis message
        analysis_text = f"Market Update. {ticker} is currently trading at {price:.2f} dollars."
        
        # Convert text to speech
        tts = gTTS(text=analysis_text, lang='en')
        tts.save("alert.mp3")

        # Play the audio in Discord
        ctx.voice_client.play(discord.FFmpegPCMAudio("alert.mp3"), after=lambda e: os.remove("alert.mp3"))
        await ctx.send(f"🔊 Announcing status for **{ticker}** in voice.")
        
    except Exception as e:
        await ctx.send(f"Error fetching data for {ticker}: {e}")


# --- Voice Client State Management ---

def is_connected_voice_client(client: object | None) -> TypeGuard[discord.VoiceClient]:
    """Guarantees the object is a non-None, connected VoiceClient."""
    if client is None:
        return False
    # This check satisfies Pyright that the object is a concrete VoiceClient
    return isinstance(client, discord.VoiceClient) and client.is_connected()


def get_trading_voice_channel(bot) -> discord.VoiceChannel | None:
    """Gets the target Voice Channel object."""
    channel = bot.get_channel(TRADING_VOICE_CHANNEL_ID)
    if isinstance(channel, discord.VoiceChannel):
        return channel
    return None

async def speak_alert(guild: discord.Guild, text: str):
    """Generates TTS audio and plays it through the voice client."""
    voice_client = guild.voice_client

    # Safety check using the TypeGuard
    if not is_connected_voice_client(voice_client):
        print("Bot is not in a voice channel or not connected, skipping TTS.")
        return

    # --- FIX 1: Define loop and generate_audio locally ---

    # Define 'loop' - Get the current event loop for running blocking code
    loop = asyncio.get_event_loop() 

    # Define 'generate_audio' - A local, blocking helper function
    def generate_audio():
        """Helper to generate the TTS file (blocking I/O)."""
        tts = gTTS(text=text, lang='en', slow=False)
        tts.save("temp_alert.mp3")
        return "temp_alert.mp3"

    try:
        # FIX 2: Now 'loop' and 'generate_audio' are defined and accessible
        file_path = await loop.run_in_executor(None, generate_audio)

        if voice_client.is_playing(): 
            voice_client.stop()

        # Play the audio stream via FFmpeg
        voice_client.play(
            discord.FFmpegPCMAudio(file_path),
            after=lambda e: os.remove(file_path) if os.path.exists(file_path) else None
        )

    except Exception as e:
        print(f"Error during TTS generation or playback: {e}")
async def send_live_alert(symbol: str, price: float, price_change: float,
                          percent_change: float):
    voice_channel = bot.get_channel(TRADING_VOICE_CHANNEL_ID)
    if not isinstance(voice_channel, discord.VoiceChannel):
        return

    guild = voice_channel.guild

    is_up = percent_change >= 0
    direction = "SPIKING HIGHER" if is_up else "PLUNGING LOWER"

    tts_message = (
        f"{symbol} {direction}! "
        f"Price is at {price:,.2f} with a change of {abs(percent_change):.2f} percent."
    )

    await speak_alert(guild, tts_message)


    
    tts_message = ""
    is_up = percent_change >= 0
    if is_up:
        tts_message = f"ATTENTION! {symbol} just broke higher, up {abs(percent_change):.2f} percent! Current price, {price:,.2f}."
    else:
        tts_message = f"ATTENTION! {symbol} is falling fast, down {abs(percent_change):.2f} percent! Current price, {price:,.2f}."

    # Find the target guild from the channel ID
    voice_channel = bot.get_channel(1454969308278161462)
    if voice_channel and isinstance(voice_channel, discord.VoiceChannel):
        await speak_alert(voice_channel.guild, tts_message)
    
    """Formats and sends the standard percentage alert."""
    channel = bot.get_channel(LIVE_ALERTS_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Alert channel ID {LIVE_ALERTS_CHANNEL_ID} is not a Text Channel or not found."
        )
        return

    is_up = percent_change >= 0
    color = discord.Color.green() if is_up else discord.Color.red()
    direction_emoji = "📈" if is_up else "📉"

    embed = discord.Embed(
        title=f"{direction_emoji} LIVE ALERT: {symbol}",
        description=
        f"Significant single trade detected: **{abs(percent_change):.2f}%** change.",
        color=color)
    embed.add_field(name="Current Price", value=f"${price:,.2f}", inline=True)
    embed.add_field(name="Change (Abs)",
                    value=f"{price_change:+.2f}",
                    inline=True)
    embed.add_field(name="Change (%)",
                    value=f"{percent_change:+.2f}%",
                    inline=True)

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    embed.set_footer(text=f"Alert Time (ET): {dt_market.strftime('%H:%M:%S')}")

    try:
        await channel.send(embed=embed)
    except discord.Forbidden:
        print(
            f"Error: Bot lacks permission to send messages in #{channel.name}."
        )
    except Exception as e:
        print(f"Error sending Discord message: {e}")


async def send_volatility_alert(symbol: str, price: float,
                                percent_change: float):
    """Formats and sends the high volatility percentage alert."""
    channel = bot.get_channel(VOLATILITY_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Volatility channel ID {VOLATILITY_CHANNEL_ID} is not a Text Channel or not found."
        )
        return

    is_up = percent_change >= 0
    color = discord.Color.gold() if is_up else discord.Color.dark_red()
    direction_emoji = "🚀" if is_up else "💥"

    embed = discord.Embed(
        title=f"{direction_emoji} HIGH VOLATILITY: {symbol}",
        description=
        f"**Extreme single-trade movement detected!** This stock is highly active.",
        color=color)
    embed.add_field(name="Current Price", value=f"${price:,.2f}", inline=True)
    embed.add_field(name="Change (%)",
                    value=f"{percent_change:+.2f}%",
                    inline=True)
    embed.add_field(name="Trigger Threshold",
                    value=f"{HIGH_VOLATILITY_THRESHOLD}%",
                    inline=True)

    dt_market = datetime.datetime.now(pytz.utc).astimezone(MARKET_TIMEZONE)
    embed.set_footer(text=f"Alert Time (ET): {dt_market.strftime('%H:%M:%S')}")

    try:
        await channel.send(embed=embed)
    except discord.Forbidden:
        print(
            f"Error: Bot lacks permission to send volatility message in #{channel.name}."
        )
    except Exception as e:
        print(f"Error sending volatility message: {e}")


async def send_halt_resume_alert(symbol: str,
                                 event_type: str,
                                 reason: Union[str, None] = None,
                                 resume_time: Union[str, None] = None):

    voice_channel = bot.get_channel(1454969308278161462)
    if not isinstance(voice_channel, discord.VoiceChannel):
        return

    guild = voice_channel.guild

    action = "HALTED" if event_type.upper() == "HALT" else "RESUMING TRADE"
    reason_text = f" due to reason code {reason}" if reason else ""

    tts_message = f"🚨 IMPORTANT MARKET ALERT! Trading in {symbol} is now {action}{reason_text}"

    await speak_alert(guild, tts_message)
    
    """Formats and sends an alert for a stock halt or resume."""
    channel = bot.get_channel(HALTS_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Halts channel ID {HALTS_CHANNEL_ID} is not a Text Channel or not found."
        )
        return

    if event_type == 'HALT':
        title = f"🔴 TRADING HALT: {symbol}"
        color = discord.Color.red()
        description = f"Trading in **{symbol}** has been halted."

        fields = [
            ("Reason", reason or "N/A", True),
        ]

        if resume_time and resume_time != "":
            fields.append(("Expected Resume Time (ET)", resume_time, True))

    elif event_type == 'RESUME':
        title = f"🟢 TRADING RESUMES: {symbol}"
        color = discord.Color.green()
        description = f"Trading in **{symbol}** has resumed after a halt."

        fields = [
            ("Previous Reason", reason or "N/A", True),
        ]
    else:
        return

    embed = discord.Embed(title=title, description=description, color=color)
    for name, value, inline in fields:
        embed.add_field(name=name, value=value, inline=inline)

    dt_market = datetime.datetime.now(pytz.utc).astimezone(MARKET_TIMEZONE)
    embed.set_footer(text=f"Alert Time (ET): {dt_market.strftime('%H:%M:%S')}")

    try:
        await channel.send(embed=embed)
    except Exception as e:
        print(f"Error sending halt/resume message: {e}")


async def initialize_breakout_data():
    """
    Fetches 52-week high/low and Average Daily Volume (ADV) for all symbols
    upon startup, caching the results.
    """
    global breakout_thresholds, reported_breakouts
    global average_daily_volume, reported_volume_today

    print("⏳ Initializing 52-Week Breakout & Average Volume Data...")

    reported_breakouts.clear()
    reported_volume_today.clear()

    tasks = []

    for symbol in MONITORED_SYMBOLS:
        url = f"{FINNHUB_REST_URL}/quote?symbol={symbol}&token={FINNHUB_API_KEY}"
        tasks.append(fetch_and_store_metrics(symbol, url))

    await asyncio.gather(*tasks)

    print(
        f"✅ Data initialized: {len(breakout_thresholds)} breakout, {len(average_daily_volume)} ADV."
    )


async def fetch_and_store_metrics(symbol, url):
    """Fetches and stores 52-week metrics and ADV for a single symbol."""
    global breakout_thresholds, average_daily_volume

    loop = asyncio.get_event_loop()
    try:

        response: requests.Response = await loop.run_in_executor(
            None, lambda: requests.get(url, timeout=5))
        response.raise_for_status()
        data = response.json()

        wh = data.get('wh')
        wl = data.get('wl')
        if wh is not None and wl is not None:
            breakout_thresholds[symbol] = {'high': wh, 'low': wl}

        # 10-Day Average Volume
        adv = data.get('av')
        if adv is not None:
            average_daily_volume[symbol] = adv

    except requests.exceptions.RequestException as e:
        # print(f"Error fetching metrics for {symbol}: {e}") # Keep silent to avoid spam
        pass
    except Exception as e:
        print(f"Unexpected error in metrics fetch for {symbol}: {e}")


# --- Breakout Alert Function ---


async def send_breakout_alert(symbol: str, price: float, breakout_type: str,
                              threshold: float):
    """Sends a high-significance 52-week breakout alert."""

    channel = bot.get_channel(BREAKOUT_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Breakout channel ID {BREAKOUT_CHANNEL_ID} is not a Text Channel or not found."
        )
        return

    if breakout_type == 'high':
        title = f"🔥 52-WEEK HIGH BREAKOUT: {symbol}"
        description = "The stock has broken through its previous 52-week price ceiling!"
        color = discord.Color.gold()
    else:
        title = f"⚠️ 52-WEEK LOW BREAKDOWN: {symbol}"
        description = "The stock has fallen below its previous 52-week floor."
        color = discord.Color.red()

    embed = discord.Embed(title=title, description=description, color=color)
    change = price - threshold
    embed.add_field(name="Current Price", value=f"${price:,.2f}", inline=True)
    embed.add_field(name=f"Previous 52-W {breakout_type.upper()}",
                    value=f"${threshold:,.2f}",
                    inline=True)
    embed.add_field(name="Breakout Margin",
                    value=f"{change:+.2f}",
                    inline=True)

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    embed.set_footer(text=f"Alert Time (ET): {dt_market.strftime('%H:%M:%S')}")

    try:
        await channel.send(embed=embed)
        reported_breakouts[symbol] = dt_market.date()
    except discord.Forbidden:
        print(
            f"Error: Bot lacks permission to send breakout message in #{channel.name}."
        )
    except Exception as e:
        print(f"Error sending breakout message: {e}")


async def send_volume_alert(symbol: str, current_volume: int,
                            avg_volume: float, factor: float):
    """Sends an alert when volume exceeds the defined average volume factor."""

    channel = bot.get_channel(UNUSUAL_VOLUME_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Volume channel ID {UNUSUAL_VOLUME_CHANNEL_ID} is not a Text Channel or not found."
        )
        return

    rvol = current_volume / avg_volume

    embed = discord.Embed(
        title=f"🚨 UNUSUAL VOLUME ALERT: {symbol}",
        description=
        f"Volume has reached **{rvol:.2f}x** the 10-day average daily volume.",
        color=discord.Color.blue())

    embed.add_field(name="Current Volume (Today)",
                    value=f"{current_volume:,}",
                    inline=True)
    embed.add_field(name="10-Day Avg. Volume",
                    value=f"{avg_volume:,.0f}",
                    inline=True)
    embed.add_field(name="Threshold",
                    value=f"{factor}x ({avg_volume * factor:,.0f})",
                    inline=True)

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    embed.set_footer(
        text=
        f"Report Time (ET): {dt_market.strftime('%H:%M:%S')} | Data is EOD Volume."
    )

    try:
        await channel.send(embed=embed)
        reported_volume_today[symbol] = dt_market.date()
    except discord.Forbidden:
        print(
            f"Error: Bot lacks permission to send volume message in #{channel.name}."
        )


@tasks.loop(minutes=30)
async def check_unusual_volume():
    """Scheduled task to check if current daily volume has exceeded the unusual threshold."""
    global average_daily_volume, reported_volume_today

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()
    day_of_week = dt_market.weekday()

    MARKET_OPEN = datetime.time(9, 30)
    MARKET_CLOSE = datetime.time(16, 0)

    if day_of_week in [5, 6
                       ] or not (MARKET_OPEN <= current_time < MARKET_CLOSE):
        return

    print(f"Checking Unusual Volume at {dt_market.strftime('%H:%M:%S ET')}")
    current_date = dt_market.date()

    for symbol in MONITORED_SYMBOLS:
        avg_vol = average_daily_volume.get(symbol)

        if avg_vol is None or reported_volume_today.get(
                symbol) == current_date:
            continue

        url = f"{FINNHUB_REST_URL}/quote?symbol={symbol}&token={FINNHUB_API_KEY}"

        loop = asyncio.get_event_loop()
        try:
            response: requests.Response = await loop.run_in_executor(
                None, lambda: requests.get(url, timeout=5))
            response.raise_for_status()
            data = response.json()

            current_volume = data.get('v')

            if current_volume is not None and avg_vol > 0:
                threshold = avg_vol * VOLUME_THRESHOLD_FACTOR

                if cast(int, current_volume) >= threshold:
                    await send_volume_alert(symbol, cast(int, current_volume),
                                            avg_vol, VOLUME_THRESHOLD_FACTOR)

        except requests.exceptions.RequestException:
            pass
        except Exception as e:
            print(f"Unexpected error in volume check for {symbol}: {e}")


async def process_finnhub_message(message: str):
    """Parses Finnhub data, checks for percentage and breakout alerts, and sends messages."""
    global last_prices

    try:

        data = json.loads(message)
    except json.JSONDecodeError:
        return

    if data.get('type') not in ['trade']:
        return

    for trade in data.get('data', []):
        symbol = trade.get('s')
        current_price = trade.get('p')

        if not symbol or current_price is None or symbol not in MONITORED_SYMBOLS:
            continue

        current_price_float = float(current_price)
        dt_market_date = datetime.datetime.now(MARKET_TIMEZONE).date()

        if symbol in breakout_thresholds and reported_breakouts.get(
                symbol) != dt_market_date:
            thresholds = breakout_thresholds[symbol]
            if current_price_float > thresholds['high'] * 1.001:
                await send_breakout_alert(symbol, current_price_float, 'high',
                                          thresholds['high'])
            elif current_price_float < thresholds['low'] * 0.999:
                await send_breakout_alert(symbol, current_price_float, 'low',
                                          thresholds['low'])

        previous_price = last_prices.get(symbol)

        if previous_price is not None:
            if previous_price != 0:
                percent_change = ((current_price_float - previous_price) /
                                  previous_price) * 100

                if abs(percent_change) >= HIGH_VOLATILITY_THRESHOLD:
                    await send_volatility_alert(symbol, current_price_float,
                                                percent_change)

                elif abs(percent_change) >= PERCENT_CHANGE_THRESHOLD:
                    price_change = current_price_float - previous_price
                    await send_live_alert(symbol, current_price_float,
                                          price_change, percent_change)

        last_prices[symbol] = current_price_float



    """Formats and sends an alert for a stock halt or resume."""
    channel = bot.get_channel(HALTS_CHANNEL_ID)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Halts channel ID {HALTS_CHANNEL_ID} is not a Text Channel or not found."
        )
        return


def fetch_current_halts() -> dict[str, dict]:
    """
    *** PLACEHOLDER FUNCTION FIX ***
    Simulates fetching real-time halt data.

    The logic is changed to be a simple switch based on the current minute, 
    unaware of the bot's internal CURRENT_HALTS state. This prevents the 
    immediate Halt -> Resume -> Halt loop.
    """
    import datetime

    current_minute = datetime.datetime.now().minute

    if current_minute % 2 != 0 and 'TSLA' in MONITORED_SYMBOLS:

        return {'TSLA': {'reason': 'T1 - News Dissemination', 'resume': ""}}

    return {}




@tasks.loop(seconds=10)
async def check_trading_halts():
    """Scheduled task to detect halts and resumes for monitored symbols."""
    global CURRENT_HALTS

    latest_halts = fetch_current_halts()

    symbols_to_resume = [s for s in CURRENT_HALTS if s not in latest_halts]

    symbols_for_new_halt = [s for s in latest_halts if s not in CURRENT_HALTS]

    for symbol in symbols_to_resume:
        reason = CURRENT_HALTS[symbol].get('reason', "N/A")
        await send_halt_resume_alert(symbol, 'RESUME', reason=reason)
        del CURRENT_HALTS[symbol]
        print(f"ALERT: Resume for {symbol}")

    for symbol in symbols_for_new_halt:

        halt_info = latest_halts[symbol]

        reason = halt_info.get('reason', "")
        resume = halt_info.get('resume', "")

        await send_halt_resume_alert(symbol,
                                     'HALT',
                                     reason=reason,
                                     resume_time=resume)
        CURRENT_HALTS[symbol] = {'reason': reason, 'resume': resume}
        print(f"ALERT: New Halt for {symbol}. Reason: {reason}")


@tasks.loop(seconds=15)
async def finnhub_listener():
    """Connects to Finnhub WebSocket and continuously listens for stock trades."""
    await bot.wait_until_ready()
    try:
        async with websockets.connect(FINNHUB_WS_URL) as websocket:
            print(
                "✅ Finnhub WebSocket connected. Subscribing to 50 symbols...")
            for symbol in MONITORED_SYMBOLS:
                subscribe_message = {"type": "subscribe", "symbol": symbol}
                await websocket.send(json.dumps(subscribe_message))
            while True:
                try:

                    message = await asyncio.wait_for(websocket.recv(),
                                                     timeout=30)

                    if isinstance(message, bytes):

                        message_str = message.decode('utf-8')
                    elif isinstance(message, str):

                        message_str = message
                    else:

                        continue

                    await process_finnhub_message(message_str)

                except asyncio.TimeoutError:
                    await websocket.ping()
                except websockets.exceptions.ConnectionClosed:
                    print(
                        "Finnhub connection closed by server. Reconnecting...")
                    break
                except Exception as e:
                    print(f"Error receiving/processing Finnhub data: {e}")
                    break
    except Exception as e:
        print(f"Finnhub Connection Error: {e}. Will retry in 15 seconds...")


async def fetch_movers_report_async(scan_type: str, token: str) -> list | None:
    """Fetches movers report asynchronously using run_in_executor."""
    url = f"{FINNHUB_REST_URL}/scan/premovers"
    params = {'token': token, 'limit': FINNHUB_REPORT_LIMIT, 'scan': scan_type}
    loop = asyncio.get_event_loop()

    try:

        response = await loop.run_in_executor(
            None, lambda: requests.get(url, params=params, timeout=10))
        response.raise_for_status()
        data = response.json()

        return data.get('movers', [])

    except requests.exceptions.RequestException as e:
        print(f"Error fetching movers report ({scan_type}): {e}")
        return None  #
    except Exception as e:
        print(f"Unexpected error in fetching movers report: {e}")
        return None











async def create_and_send_movers_report(channel_id: int, title: str,
                                        scan_type: str, color: discord.Color):
    """
    Fetches market movers data and formats/sends a Discord embed report.
    This function must be async because it awaits the API fetch and the Discord message send.
    """

    movers = await fetch_movers_report_async(scan_type, FINNHUB_API_KEY)

    channel = bot.get_channel(channel_id)

    if not isinstance(channel, discord.TextChannel):
        print(
            f"Error: Movers channel ID {channel_id} is not a Text Channel or not found."
        )
        return

    # Check for API failure (None) or no data ([]).
    if movers is None or not movers:
        # channel is defined here, so this await is safe.
        await channel.send(
            f"❌ **{title} Report:** Could not fetch data from Finnhub, or no movers found.",
            delete_after=60)
        return

    # 3. Data Processing and Formatting
    movers.sort(key=lambda x: x.get('changePercent', 0.0),
                reverse=(scan_type == 'gainers'))

    # Initializing 'description_lines'
    description_lines = []

    # 4. Loop (Your snippet starts here conceptually)
    for i, mover in enumerate(movers[:FINNHUB_REPORT_LIMIT]):
        symbol = mover.get('symbol', 'N/A')
        price = mover.get('last', 0.0)
        percent = mover.get('changePercent', 0.0)
        volume = mover.get('volume', 0)
        # description_lines is appended to here
        description_lines.append(
            f"**{i+1}. {symbol}** | Price: ${price:,.2f} | **{percent:+.2f}%** | Vol: {volume:,}"
        )

    # 5. Embed Creation
    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)

    # description_lines and title/color are used here
    embed = discord.Embed(title=title,
                          description="\n".join(description_lines),
                          color=color)
    embed.set_footer(
        text=
        f"Report Time (ET): {dt_market.strftime('%H:%M:%S')} | Data Source: Finnhub"
    )

    # 6. Sending Message
    try:
        # await channel.send is now inside async def and uses defined variables
        await channel.send(embed=embed)
    except discord.Forbidden:
        print(
            f"Error: Bot lacks permission to send report in #{channel.name}.")


PRE_START = datetime.time(4, 0)  # 4:00 AM ET (Pre-Market Start)
MARKET_OPEN = datetime.time(9, 30)  # 9:30 AM ET (Market Open)
MARKET_CLOSE = datetime.time(16, 0)  # 4:00 PM ET (Market Close)
AFTER_CLOSE = datetime.time(20, 0)  # 8:00 PM ET (After-Hours Close)
# MARKET_TIMEZONE: pytz.timezone('US/Eastern') should also be defined globally.


@tasks.loop(minutes=5)
async def report_movers():
    """
    Scheduled task to check if the current time falls within pre-market 
    or after-hours trading windows and send the relevant movers report.
    """
    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()
    day_of_week = dt_market.weekday()  # Monday is 0, Sunday is 6

    # 1. Skip on Weekends (Saturday=5, Sunday=6)
    if day_of_week >= 5:
        return

    # NOTE: The second 'if day_of_week in [5, 6]: return' has been removed as it was redundant.

    # 2. Pre-Market Report (4:00 AM ET to 9:29:59 AM ET)
    if PRE_START <= current_time < MARKET_OPEN:
        print(
            f"Generating Pre-Market Report at {dt_market.strftime('%H:%M:%S ET')}"
        )

        # Ensure create_and_send_movers_report is called and AWAITED
        await create_and_send_movers_report(channel_id=PRE_MOVERS_CHANNEL_ID,
                                            title="📈 PRE-MARKET TOP GAINERS",
                                            scan_type='gainers',
                                            color=discord.Color.green())
        await create_and_send_movers_report(channel_id=PRE_MOVERS_CHANNEL_ID,
                                            title="📉 PRE-MARKET TOP LOSERS",
                                            scan_type='losers',
                                            color=discord.Color.red())

    # 3. After-Hours Report (4:00 PM ET to 7:59:59 PM ET)
    elif MARKET_CLOSE <= current_time < AFTER_CLOSE:
        print(
            f"Generating After-Hours Report at {dt_market.strftime('%H:%M:%S ET')}"
        )

        # Ensure create_and_send_movers_report is called and AWAITED
        await create_and_send_movers_report(channel_id=AFTER_MOVERS_CHANNEL_ID,
                                            title="📈 AFTER-HOURS TOP GAINERS",
                                            scan_type='gainers',
                                            color=discord.Color.green())
        await create_and_send_movers_report(channel_id=AFTER_MOVERS_CHANNEL_ID,
                                            title="📉 AFTER-HOURS TOP LOSERS",
                                            scan_type='losers',
                                            color=discord.Color.red())

    # No report is generated during the core market hours (9:30 AM to 4:00 PM ET)
    # or outside of the defined pre/after-market windows (8:00 PM to 3:59 AM ET).


def is_channel_allowed(channel_id: int, dt_market: datetime.datetime) -> bool:
    """Checks if a message is allowed in the given channel at the current market time."""
    day_of_week = dt_market.weekday()
    current_time = dt_market.time()

    PRE_START = datetime.time(4, 0)
    MARKET_OPEN = datetime.time(9, 30)
    MARKET_CLOSE = datetime.time(16, 0)
    AFTER_CLOSE = datetime.time(20, 0)

    is_weekend = day_of_week in [5, 6]

    if channel_id == MARKET_CHANNELS['WEEKEND']:
        return is_weekend
    if channel_id == MARKET_CHANNELS['OVERNIGHT']:
        if is_weekend: return False
        is_overnight = (current_time >= AFTER_CLOSE) or (current_time
                                                         < PRE_START)
        return is_overnight
    else:
        if is_weekend: return False
        if channel_id == MARKET_CHANNELS['PRE_MARKET']:
            return PRE_START <= current_time < MARKET_OPEN
        if channel_id == MARKET_CHANNELS['REGULAR_TRADING']:
            return MARKET_OPEN <= current_time < MARKET_CLOSE
        if channel_id == MARKET_CHANNELS['AFTER_MARKET']:
            return MARKET_CLOSE <= current_time < AFTER_CLOSE
        return True


@tasks.loop(minutes=1)
async def purge_channels():
    """Checks the time every minute and performs a message purge if the scheduled time is reached."""
    global reported_breakouts, reported_volume_today

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()
    day_of_week = dt_market.weekday()

    # Midnight Purge (Regular Channels) and Daily Reset
    if current_time.hour == DAILY_PURGE_TIME.hour and current_time.minute == DAILY_PURGE_TIME.minute:
        print(
            f"[{dt_market.strftime('%Y-%m-%d %H:%M:%S ET')}] Market Guard: Initiating Midnight Purge..."
        )

        reported_breakouts.clear()
        reported_volume_today.clear()
        print("Alert tracking reset for the new day.")

        for channel_id in MIDNIGHT_PURGE_CHANNELS:
            channel = bot.get_channel(channel_id)
            if isinstance(channel, discord.TextChannel):
                try:
                    deleted = await channel.purge(limit=1000)
                    print(
                        f"Market Guard: Cleared {len(deleted)} messages from #{channel.name}."
                    )
                    await channel.send(
                        f"🗑️ **Market Guard:** Channel cleared. Daily reset complete. (Purge triggered at 12:00 AM ET)",
                        delete_after=15)
                except discord.Forbidden:
                    print(
                        f"Error: Market Guard lacks 'Manage Messages' permission for #{channel.name}."
                    )
                except Exception as e:
                    print(f"Error purging channel #{channel.name}: {e}")

    # 4:00 AM Purge (Overnight Channel)
    if current_time.hour == OVERNIGHT_PURGE_TIME.hour and current_time.minute == OVERNIGHT_PURGE_TIME.minute:
        channel = bot.get_channel(OVERNIGHT_PURGE_CHANNEL)
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.purge(limit=1000)
                await channel.send(
                    f"🗑️ **Market Guard:** Overnight channel cleared. Pre-Market is now active. (Purge triggered at 4:00 AM ET)",
                    delete_after=15)
            except discord.Forbidden:
                pass
            except Exception as e:
                print(f"Error purging channel #{channel.name}: {e}")

    # Monday 4:00 AM Purge (Weekend Channel)
    if day_of_week == 0 and current_time.hour == WEEKEND_PURGE_TIME.hour and current_time.minute == WEEKEND_PURGE_TIME.minute:
        channel = bot.get_channel(WEEKEND_PURGE_CHANNEL)
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.purge(limit=1000)
                await channel.send(
                    f"🗑️ **Market Guard:** Weekend channel cleared. Welcome back to the trading week! (Purge triggered Monday at 4:00 AM ET)",
                    delete_after=15)
            except discord.Forbidden:
                pass
            except Exception as e:
                print(f"Error purging channel #{channel.name}: {e}")


@bot.event
async def on_ready():
    """Prints bot connection status and starts the background tasks."""
    print(f'🛡️ **Market Guard** is logged in as {bot.user}')
    print('----------------------------------')
    await bot.change_presence(activity=discord.Game(
        name="Guarding the Market Hours & Watching Breakouts/Volume"))

    await initialize_breakout_data()

    if not purge_channels.is_running():
        purge_channels.start()
        print("✅ Scheduled purge task started.")

    if not finnhub_listener.is_running():
        finnhub_listener.start()
        print("✅ Finnhub WebSocket listener task started.")

    if not report_movers.is_running():
        report_movers.start()
        print("✅ Movers Report task started (Running every 5 minutes).")

    if not check_unusual_volume.is_running():
        check_unusual_volume.start()
        print("✅ Unusual Volume Check started (Running every 30 minutes).")

    if not check_trading_halts.is_running():
        check_trading_halts.start()
        print("✅ Trading Halts check started (Running every 10 seconds).")


@bot.event
async def on_message(message: discord.Message):
    """Handles time restrictions on messages by deleting them if sent outside the allowed window."""

    if message.author == bot.user:
        return

    if message.channel.id in MARKET_CHANNELS.values():

        dt_utc = datetime.datetime.now(pytz.utc)
        dt_market = dt_utc.astimezone(MARKET_TIMEZONE)

        if isinstance(message.channel,
                      discord.TextChannel) and not is_channel_allowed(
                          message.channel.id, dt_market):

            try:
                await message.delete()

                channel_name = next(name
                                    for name, id in MARKET_CHANNELS.items()
                                    if id == message.channel.id)

                if channel_name == 'WEEKEND':
                    allowed_time = "All Day Saturday & Sunday"
                elif channel_name == 'OVERNIGHT':
                    allowed_time = "8:00 PM ET to 4:00 AM ET (M-F)"
                elif channel_name == 'PRE_MARKET':
                    allowed_time = "4:00 AM ET to 9:30 AM ET"
                elif channel_name == 'REGULAR_TRADING':
                    allowed_time = "9:30 AM ET to 4:00 PM ET"
                elif channel_name == 'AFTER_MARKET':
                    allowed_time = "4:00 PM ET to 8:00 PM ET"
                else:
                    allowed_time = "N/A"

                warning_message = (
                    f"🛑 **MESSAGE DELETED** (by **Market Guard**) 🛑\n"
                    f"{message.author.mention}, messages in **#{channel_name}** are restricted during the current time.\n"
                    f"**Allowed Time:** `{allowed_time}`\n"
                    f"**Current Market Time:** `{dt_market.strftime('%A, %I:%M %p ET')}`"
                )

                temp_msg = await message.channel.send(warning_message)
                await temp_msg.delete(delay=10)

            except discord.Forbidden:
                print(
                    f"ERROR: Market Guard cannot delete message in channel {message.channel.name}. Check permissions."
                )
            except Exception as e:
                print(f"An unexpected error occurred: {e}")

    await bot.process_commands(message)


# --- Command Section ---


@bot.command(name='status')
async def market_status(ctx):
    """Checks and reports the current market session and open channel."""

    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()
    day_of_week = dt_market.weekday()

    PRE_START = datetime.time(4, 0)
    MARKET_OPEN = datetime.time(9, 30)
    MARKET_CLOSE = datetime.time(16, 0)
    AFTER_CLOSE = datetime.time(20, 0)

    status = "MARKET CLOSED"
    open_channel_name = None

    if day_of_week in [5, 6]:
        status = "🎉 **WEEKEND**"
        open_channel_name = "WEEKEND"
    elif day_of_week in [0, 1, 2, 3, 4]:
        if PRE_START <= current_time < MARKET_OPEN:
            status = "🟢 **PRE-MARKET** (4:00 AM - 9:30 AM ET)"
            open_channel_name = "PRE_MARKET"
        elif MARKET_OPEN <= current_time < MARKET_CLOSE:
            status = "🟢 **REGULAR TRADING** (9:30 AM - 4:00 PM ET)"
            open_channel_name = "REGULAR_TRADING"
        elif MARKET_CLOSE <= current_time < AFTER_CLOSE:
            status = "🟢 **AFTER-MARKET** (4:00 PM - 8:00 PM ET)"
            open_channel_name = "AFTER_MARKET"
        elif current_time >= AFTER_CLOSE or current_time < PRE_START:
            status = "🔴 **OVERNIGHT** (8:00 PM - 4:00 AM ET)"
            open_channel_name = "OVERNIGHT"

    open_channel_mention = "N/A"
    if open_channel_name:
        channel_id = MARKET_CHANNELS.get(open_channel_name)
        channel = bot.get_channel(channel_id)
        if channel and isinstance(channel, discord.TextChannel):
            open_channel_mention = channel.mention

    embed = discord.Embed(
        title="🛡️ Market Guard Status",
        description=f"Current Market Session: {status}",
        color=discord.Color.green() if '🟢' in status else discord.Color.red())

    embed.add_field(
        name="Current Time (ET)",
        value=f"**{dt_market.strftime('%A, %B %d, %I:%M:%S %p ET')}**",
        inline=False)
    embed.add_field(name="Active Channel",
                    value=f"{open_channel_mention} (`#{open_channel_name}`)",
                    inline=False)

    await ctx.send(embed=embed)


    @tasks.loop(minutes=1)
    async def voice_automation():
        # Ensure bot is ready before proceeding
        await bot.wait_until_ready()

        # 1. TIME CALCULATION (Defines current_time and day_of_week)
        import datetime
        import pytz # Assuming you have this imported globally

        # Define your timezones and targets globally if they aren't already
        # MARKET_TIMEZONE = pytz.timezone('America/New_York')
        # JOIN_TIME = datetime.time(hour=9, minute=25)
        # LEAVE_TIME = datetime.time(hour=16, minute=10)

        dt_utc = datetime.datetime.now(pytz.utc)
        dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
        current_time = dt_market.time() 
        day_of_week = dt_market.weekday() # 0=Monday, 6=Sunday

        # Skip on Weekends (Saturday=5, Sunday=6)
        if day_of_week >= 5:
            return

        # 2. CHANNEL RETRIEVAL (Defines target_channel)
        # This function must be defined elsewhere, but ensures the variable is set here.
        # get_trading_voice_channel() needs to be defined to retrieve the channel object from the bot.
        target_channel = get_trading_voice_channel(bot) 

        # TRADING_VOICE_CHANNEL_ID is assumed to be a global constant
        if not target_channel:
            print(f"Error: Target voice channel ID {TRADING_VOICE_CHANNEL_ID} not found or is not a Voice Channel.")
            return 

        # 3. VOICE CLIENT RETRIEVAL (Defines guild and voice_client)
        guild = target_channel.guild
        voice_client = guild.voice_client

        # --- Auto-JOIN Logic (9:25 AM ET) ---
        if current_time.hour == JOIN_TIME.hour and current_time.minute == JOIN_TIME.minute:

            # Check if the bot is NOT connected (Using Type Guard is recommended here)
            if not is_connected_voice_client(voice_client): # Assuming TypeGuard is in use
                print(f"[{dt_market.strftime('%H:%M:%S ET')}] Auto-joining voice channel...")
                await target_channel.connect()

                # Announce the start 
                await speak_alert(guild, "Market Guard is online. Trading begins in five minutes.")

        # --- Auto-LEAVE Logic (4:10 PM ET) ---
        elif current_time.hour == LEAVE_TIME.hour and current_time.minute == LEAVE_TIME.minute:

            # Check if the bot IS connected (Using Type Guard is recommended here)
            if is_connected_voice_client(voice_client): # Assuming TypeGuard is in use
                print(f"[{dt_market.strftime('%H:%M:%S ET')}] Auto-leaving voice channel...")
                await speak_alert(guild, "Market Guard is signing off. Trading hours are now closed.")

                # Need to import asyncio
                import asyncio 
                await asyncio.sleep(5) 
                await voice_client.disconnect(force=True)


# --- Run the Bot ---

if __name__ == '__main__':
    if not BOT_TOKEN or BOT_TOKEN == 'YOUR_BOT_TOKEN':
        print("\n--- CRITICAL ERROR ---")
        print("Please set the DISCORD_BOT_TOKEN environment variable.")
        print("----------------------")
    else:
        try:
            # Note: discord.LoginFailure will be raised if the token is wrong
            # The bot is run here
            bot.run(BOT_TOKEN)
        except discord.LoginFailure:
            print("\n--- LOGIN FAILURE ---")
            print(
                "The provided bot token is invalid. Please check the BOT_TOKEN variable."
            )
            print("---------------------")
        except Exception as e:
            print(f"An error occurred while running the bot: {e}")
