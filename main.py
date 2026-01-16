from contextlib import closing

import discord
import os
import logging

import psycopg2
from discord.ext import commands
from discord import app_commands, Guild
from dotenv import load_dotenv

# Load all env vars
load_dotenv()

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('discord.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

intents = discord.Intents.default()
intents.message_content = True

handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')

bot = commands.Bot(command_prefix='$', intents=intents, application_id=1458177310799822963)

guild: Guild = None

def get_db_connection():
    return psycopg2.connect(host="db.homelab.com", database="folkbot", user="folkbot", password=os.getenv('DB_PWD'))

@bot.event
async def on_ready():
    logging.log(logging.INFO, f'Successful login as user {bot.user}')
    try:
        local_guild = discord.Object(id=int(os.getenv('GUILD_ID')))
        logging.log(logging.DEBUG, f'Attempting to sync commands to guild {local_guild}')
        bot.tree.copy_global_to(guild=local_guild)
        synced = await bot.tree.sync(guild=local_guild)
        logging.log(logging.INFO, f'Synced {len(synced)} command(s) to guild')
    except Exception as e:
        logging.log(logging.ERROR, f'Failed to sync commands: {e}')
        exit(1)

    global guild
    guild = bot.get_guild(int(os.getenv('GUILD_ID')))

@bot.tree.command(name="print_db", description="Prints all entries in the friend_point DB")
async def print_db(interaction: discord.Interaction):
    with closing(get_db_connection()) as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM friend_points ORDER BY total DESC")
            rows = cursor.fetchall()
            embed = discord.Embed(
                title="Friend Point Totals",
                color=discord.Color.gold(),
                timestamp=discord.utils.utcnow(),
            )
            text = ""
            for (uid, score) in rows:
                # Convert the UID into member info
                member = await guild.fetch_member(uid)
                # Write out an entry
                text += f'**{member.display_name}**: {score}\n'
            embed.description = text
            await interaction.response.send_message(embed=embed)

@bot.tree.command(name="update_friend_points", description="Update the friend point total for a given user.")
@app_commands.describe(
    user="The user to adjust points for.",
    delta="The change in current point total."
)
async def update_friend_points(interaction: discord.Interaction, user: discord.Member, delta: int):
    logging.log(logging.INFO, f'Attempting to update friend points for {user} by {delta}')

    # Before anything, validate the user. If it's not me, they must be punished!
    badboy = False
    logging.log(logging.INFO, f'{interaction.user.id} - {os.getenv("USER_ID")}')
    if interaction.user.id != int(os.getenv('USER_ID')):
        # Replace the delta with one, and the user with the original sender
        user = interaction.user
        delta = -1
        badboy = True

    with closing(get_db_connection()) as conn:
        with conn.cursor() as cursor:
            # Check if this user exists
            cursor.execute("SELECT * FROM friend_points WHERE uid = %s;", (user.id,))
            rows = cursor.fetchall()
            if len(rows) == 0:
                # This user needs to be added fresh
                # await interaction.response.send_message(f'Updating friend points for {user}...')
                cursor.execute("INSERT INTO friend_points (uid, total) VALUES (%s, %s);", (user.id, delta,))
                conn.commit()
                if badboy:
                    await interaction.response.send_message(f'User {user} now has {delta} friend points because they tried to edit friend points without permission. :middle_finger:')
                else:
                    await interaction.response.send_message(f'User {user} now has {delta} friend points.')

            elif len(rows) == 1:
                # We found our user, update
                newval = int(rows[0][1]) + delta
                # await interaction.response.send_message(f'Updating friend points for {user}...')
                cursor.execute("UPDATE friend_points SET total = %s WHERE uid = %s;", (newval, user.id,))
                conn.commit()
                if badboy:
                    await interaction.response.send_message(
                        f'User {user} now has {newval} friend points because they tried to edit friend points without permission. :middle_finger:')
                else:
                    await interaction.response.send_message(f'User {user} now has {newval} friend points.')

            else:
                # Something went horribly wrong
                logging.log(logging.ERROR, f"Found {len(rows)} entries for {user}. Not updating.")

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    await bot.process_commands(message)

bot.run(token=os.getenv('DISCORD_TOKEN'),log_handler=handler)