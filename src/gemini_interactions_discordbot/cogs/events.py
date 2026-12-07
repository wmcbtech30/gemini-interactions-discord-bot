import asyncio
from contextlib import nullcontext

import discord
from discord.ext import commands

from gemini_interactions_discordbot import BotClient
from gemini_interactions_discordbot.gemini import Agent
from gemini_interactions_discordbot.gemini.threads import clear_thread_id


# message chunker, splits messages to list
def chunk_message(message: str, chunk_size: int = 2000) -> list[str]:
    return [message[i : i + chunk_size] for i in range(0, len(message), chunk_size)]


class EventListeners(commands.Cog):
    def __init__(self, bot: BotClient):  # pyright: ignore[reportMissingSuperCall]
        self.bot: BotClient = bot
        self._attachment_semaphore: asyncio.Semaphore = asyncio.Semaphore(1)

    # clear message
    @commands.slash_command(description="Clear your messages")
    async def clear(self, ctx: discord.ApplicationContext):
        # defer and ephemeral
        _ = await ctx.defer(ephemeral=True)

        # clear
        _ = await clear_thread_id(ctx.author.id)
        _ = await ctx.respond("Messages cleared.")

    # on_message
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        # Ignore messages from the bot itself
        if message.author == self.bot.user:
            return

        # Do not respond if its not a direct mention
        if not f"<@{self.bot.user.id}>" in message.content:  # pyright: ignore[reportOptionalMemberAccess]
            return

        # Strip mention of bot ID
        cleaned_message = message.content.replace(f"<@{self.bot.user.id}>", "").strip()  # pyright: ignore[reportOptionalMemberAccess]

        # Init agent
        agent_instance = Agent(self.bot, message)

        # Generate response (serialize attachment turns to bound peak RAM on small VMs)
        limiter = self._attachment_semaphore if message.attachments else nullcontext()
        try:
            async with limiter, message.channel.typing():
                response = await agent_instance.generate_response(cleaned_message)

            # Send response
            for chunk in chunk_message(response):
                _ = await message.channel.send(chunk)
        except Exception:
            _ = await message.channel.send(
                f"<@{message.author.id}> an error occurred when generating a response."
            )
            raise


def setup(bot: BotClient):
    bot.add_cog(EventListeners(bot))
