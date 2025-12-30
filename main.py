import discord
from discord.ext import commands, tasks
import datetime
import pytz

# --- Configuration Section ---

# 1. REPLACE 'YOUR_BOT_TOKEN' with your actual Discord Bot Token
BOT_TOKEN = 'MTQ1NDYxNDYzNTc5MjgzMDcyNA.GXNJj2.MTijBM5Boo_mWGEbZ8tRMFyefPvYjNm-BXPf6M' 

# 2. Channel IDs mapping to their allowed time windows (ALL in Eastern Time - ET)
# NOTE: The bot requires 'Manage Messages' permission in all these channels for the purge/deletion functions to work.
MARKET_CHANNELS = {
    # Pre Market: 4:00 AM ET to 9:30 AM ET (M-F)
    'PRE_MARKET': 1454593590058811554, 
    
    # Regular Trading: 9:30 AM ET to 4:00 PM ET (M-F)
    'REGULAR_TRADING': 1454593446772867316, 
    
    # After Market: 4:00 PM ET to 8:00 PM ET (M-F)
    'AFTER_MARKET': 1454593758652928041,
    
    # Overnight/Weekend: 8:00 PM ET to 4:00 AM ET AND on Weekends
    'OVERNIGHT_WEEKEND': 1454620355132915813 
}

# Timezone for the US Stock Market (Eastern Time)
MARKET_TIMEZONE = pytz.timezone('America/New_York')

# Purge Times (in 24-hour format, ET)
# Trading, Pre, After Market clear at 12:00 AM (midnight)
DAILY_PURGE_TIME = datetime.time(0, 0) 
# Overnight/Weekend clears at 6:00 AM
OVERNIGHT_PURGE_TIME = datetime.time(6, 0) 

# Lists for easier loop handling
MIDNIGHT_PURGE_CHANNELS = [
    MARKET_CHANNELS['PRE_MARKET'],
    MARKET_CHANNELS['REGULAR_TRADING'],
    MARKET_CHANNELS['AFTER_MARKET']
]
OVERNIGHT_PURGE_CHANNEL = MARKET_CHANNELS['OVERNIGHT_WEEKEND']

# --- Market Time Check Logic ---

def is_channel_allowed(channel_id: int, dt_market: datetime.datetime) -> bool:
    """Checks if a message is allowed in the given channel at the current market time."""
    day_of_week = dt_market.weekday() # 0=Monday, 6=Sunday
    current_time = dt_market.time()

    # Time boundaries (in datetime.time objects)
    PRE_START = datetime.time(4, 0)   
    MARKET_OPEN = datetime.time(9, 30)  
    MARKET_CLOSE = datetime.time(16, 0) 
    AFTER_CLOSE = datetime.time(20, 0) 

    is_weekend = day_of_week in [5, 6]

    # Overnight/Weekend Channel Rule
    if channel_id == MARKET_CHANNELS['OVERNIGHT_WEEKEND']:
        if is_weekend:
            return True
        is_overnight = (current_time >= AFTER_CLOSE) or (current_time < PRE_START)
        return is_overnight
        
    # Weekday Trading Channels Rule (Pre, Regular, After)
    else:
        if is_weekend:
            return False 

        if channel_id == MARKET_CHANNELS['PRE_MARKET']:
            return PRE_START <= current_time < MARKET_OPEN
        
        if channel_id == MARKET_CHANNELS['REGULAR_TRADING']:
            return MARKET_OPEN <= current_time < MARKET_CLOSE

        if channel_id == MARKET_CHANNELS['AFTER_MARKET']:
            return MARKET_CLOSE <= current_time < AFTER_CLOSE

        return True 


# --- Bot Initialization and Events ---

intents = discord.Intents.default()
# MUST be enabled in the Discord Developer Portal as well.
intents.message_content = True 
intents.messages = True 

bot = commands.Bot(command_prefix='!', intents=intents)

# --- Scheduled Purge Logic ---

@tasks.loop(minutes=1)
async def purge_channels():
    """Checks the time every minute and performs a message purge if the scheduled time is reached."""
    
    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()

    # --- Purge Logic for Regular Channels (12:00 AM ET) ---
    if current_time.hour == DAILY_PURGE_TIME.hour and current_time.minute == DAILY_PURGE_TIME.minute:
        print(f"[{dt_market.strftime('%Y-%m-%d %H:%M:%S ET')}] Market Guard: Initiating Midnight Purge...")
        
        for channel_id in MIDNIGHT_PURGE_CHANNELS:
            channel = bot.get_channel(channel_id)
            if channel:
                try:
                    # Purge up to the last 1000 messages (Discord limit prevents messages > 14 days old)
                    deleted = await channel.purge(limit=1000) 
                    print(f"Market Guard: Cleared {len(deleted)} messages from #{channel.name}.")
                    
                    await channel.send(
                        f"🗑️ **Market Guard:** Channel cleared. Daily reset complete. (Purge triggered at 12:00 AM ET)",
                        delete_after=15
                    )
                except discord.Forbidden:
                    print(f"Error: Market Guard lacks 'Manage Messages' permission for #{channel.name}.")
                except Exception as e:
                    print(f"Error purging channel #{channel.name}: {e}")

    # --- Purge Logic for Overnight/Weekend Channel (6:00 AM ET) ---
    if current_time.hour == OVERNIGHT_PURGE_TIME.hour and current_time.minute == OVERNIGHT_PURGE_TIME.minute:
        print(f"[{dt_market.strftime('%Y-%m-%d %H:%M:%S ET')}] Market Guard: Initiating 6:00 AM Purge...")
        
        channel = bot.get_channel(OVERNIGHT_PURGE_CHANNEL)
        if channel:
            try:
                deleted = await channel.purge(limit=1000) 
                print(f"Market Guard: Cleared {len(deleted)} messages from #{channel.name}.")
                
                await channel.send(
                    f"🗑️ **Market Guard:** Overnight/Weekend channel cleared. Preparing for Pre-Market session. (Purge triggered at 6:00 AM ET)",
                    delete_after=15
                )
            except discord.Forbidden:
                print(f"Error: Market Guard lacks 'Manage Messages' permission for #{channel.name}.")
            except Exception as e:
                print(f"Error purging channel #{channel.name}: {e}")


@bot.event
async def on_ready():
    """Prints bot connection status and starts the background task."""
    print(f'🛡️ **Market Guard** is logged in as {bot.user}')
    print(f'Active Market Timezone: {MARKET_TIMEZONE}')
    print(f'Monitoring Channels: {", ".join(MARKET_CHANNELS.keys())}')
    print('----------------------------------')
    await bot.change_presence(activity=discord.Game(name="Guarding the Market Hours"))
    
    # Start the scheduled purge task
    if not purge_channels.is_running():
        purge_channels.start()
        print("✅ Scheduled purge task started.")

@bot.event
async def on_message(message: discord.Message):
    """Handles time restrictions on messages by deleting them if sent outside the allowed window."""
    
    if message.author == bot.user:
        return

    if message.channel.id in MARKET_CHANNELS.values():
        
        dt_utc = datetime.datetime.now(pytz.utc)
        dt_market = dt_utc.astimezone(MARKET_TIMEZONE)

        if not is_channel_allowed(message.channel.id, dt_market):
            
            try:
                await message.delete()
                
                # Dynamic warning message based on channel
                channel_name = next(name for name, id in MARKET_CHANNELS.items() if id == message.channel.id)
                
                # Define allowed time for the warning
                if channel_name == 'OVERNIGHT_WEEKEND':
                    allowed_time = "8:00 PM ET to 4:00 AM ET (and all weekend)"
                elif channel_name == 'PRE_MARKET':
                    allowed_time = "4:00 AM ET to 9:30 AM ET"
                elif channel_name == 'REGULAR_TRADING':
                    allowed_time = "9:30 AM ET to 4:00 PM ET"
                elif channel_name == 'AFTER_MARKET':
                    allowed_time = "4:00 PM ET to 8:00 PM ET"

                warning_message = (
                    f"🛑 **MESSAGE DELETED** (by **Market Guard**) 🛑\n"
                    f"{message.author.mention}, messages in **#{channel_name}** are restricted during the current time.\n"
                    f"**Allowed Time:** `{allowed_time}`\n"
                    f"**Current Market Time:** `{dt_market.strftime('%A, %I:%M %p ET')}`"
                )
                
                temp_msg = await message.channel.send(warning_message)
                await temp_msg.delete(delay=10) 
                
            except discord.Forbidden:
                print(f"ERROR: Market Guard cannot delete message in channel {message.channel.name}. Check permissions.")
            except Exception as e:
                print(f"An unexpected error occurred: {e}")

    await bot.process_commands(message)

    # --- New Command Section ---

@bot.command(name='status')
async def market_status(ctx):
    """Checks and reports the current market session and open channel."""
    
    # Restrict this command to admins or specific roles if desired
    # For now, anyone can use it, but typically you'd add:
    # @commands.has_permissions(administrator=True)
    # async def market_status(ctx): 
    
    # 1. Get current time in Market Timezone (ET)
    dt_utc = datetime.datetime.now(pytz.utc)
    dt_market = dt_utc.astimezone(MARKET_TIMEZONE)
    current_time = dt_market.time()
    day_of_week = dt_market.weekday() # 0=Monday, 6=Sunday

    # Time boundaries (in datetime.time objects)
    PRE_START = datetime.time(4, 0)   # 4:00 AM ET
    MARKET_OPEN = datetime.time(9, 30)  # 9:30 AM ET
    MARKET_CLOSE = datetime.time(16, 0) # 4:00 PM ET
    AFTER_CLOSE = datetime.time(20, 0) # 8:00 PM ET

    status = "MARKET CLOSED"
    open_channel_name = MARKET_CHANNELS['OVERNIGHT_WEEKEND'] # Default to overnight channel ID
    
    # Check Weekend
    if day_of_week in [5, 6]:
        status = "**WEEKEND**"
        open_channel_name = "OVERNIGHT_WEEKEND"
    
    # Check Weekday Sessions (Monday to Friday)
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
             open_channel_name = "OVERNIGHT_WEEKEND"

    # Convert the channel name back to a mentionable channel object
    open_channel_id = MARKET_CHANNELS[open_channel_name]
    open_channel_mention = bot.get_channel(open_channel_id).mention

    # Create the embed response
    embed = discord.Embed(
        title="🛡️ Market Guard Status",
        description=f"Current Market Session: {status}",
        color=discord.Color.green() if '🟢' in status else discord.Color.red()
    )
    
    embed.add_field(
        name="Current Time (ET)", 
        value=f"**{dt_market.strftime('%A, %B %d, %I:%M:%S %p ET')}**", 
        inline=False
    )
    embed.add_field(
        name="Active Channel", 
        value=f"{open_channel_mention} (`#{open_channel_name}`)", 
        inline=False
    )
    
    await ctx.send(embed=embed)

# --- End of New Command Section ---


# --- Run the Bot ---

if __name__ == '__main__':
    if BOT_TOKEN == 'YOUR_BOT_TOKEN':
        print("\n--- CRITICAL ERROR ---")
        print("Please replace 'YOUR_BOT_TOKEN' in the code with your actual bot token.")
        print("----------------------")
    else:
        try:
            bot.run(BOT_TOKEN)
        except discord.LoginFailure:
            print("\n--- LOGIN FAILURE ---")
            print("The provided bot token is invalid. Please check the BOT_TOKEN variable.")
            print("---------------------")
        except Exception as e:
            print(f"An error occurred while running the bot: {e}")