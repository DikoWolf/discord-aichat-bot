import os
import sys
import asyncio
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv

import nextcord
from nextcord import Embed, Interaction, ButtonStyle
from nextcord.ui import Button, View
from nextcord.ext import commands

from google import genai
from openai import AsyncOpenAI

# Load environment variables
load_dotenv()

# ═══════════════════════════════════════════════════════════
# PREMIUM CONFIGURATION
# ═══════════════════════════════════════════════════════════
class Config:
    DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    GEMINI_API_KEY_2 = os.getenv('GEMINI_API_KEY_2')
    GEMINI_API_KEY_3 = os.getenv('GEMINI_API_KEY_3')
    OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')
    GROQ_API_KEY = os.getenv('GROQ_API_KEY')
    CLIENT_ID = os.getenv('CLIENT_ID')
    
    @classmethod
    def get_gemini_keys(cls):
        """Get all available Gemini API keys"""
        keys = []
        if cls.GEMINI_API_KEY:
            keys.append(cls.GEMINI_API_KEY)
        if cls.GEMINI_API_KEY_2:
            keys.append(cls.GEMINI_API_KEY_2)
        if cls.GEMINI_API_KEY_3:
            keys.append(cls.GEMINI_API_KEY_3)
        return keys
    PREMIUM_COLOR = 0x9B59B6
    SUCCESS_COLOR = 0x2ECC71
    ERROR_COLOR = 0xE74C3C
    INFO_COLOR = 0x3498DB
    MAX_HISTORY = 15
    TYPING_SPEED = 100
    BRAND_NAME = 'Neural AI'

# Validation
if not Config.DISCORD_TOKEN or not Config.GEMINI_API_KEY:
    print('❌ Missing required environment variables')
    exit(1)

# ═══════════════════════════════════════════════════════════
# INITIALIZE SERVICES
# ═══════════════════════════════════════════════════════════

# Multi-key Gemini rotation
gemini_clients = {}
gemini_key_status = {}  # Track which keys are rate limited

for idx, key in enumerate(Config.get_gemini_keys(), 1):
    gemini_clients[f'key_{idx}'] = genai.Client(api_key=key)
    gemini_key_status[f'key_{idx}'] = {'available': True, 'retry_after': 0}

# OpenRouter client (fallback)
openrouter_client = None
if Config.OPENROUTER_API_KEY:
    openrouter_client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=Config.OPENROUTER_API_KEY
    )

# Groq client (fallback #2 - 1M tokens/day free)
groq_client = None
if Config.GROQ_API_KEY:
    groq_client = AsyncOpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=Config.GROQ_API_KEY
    )

def get_available_gemini_client():
    """Get first available Gemini client, or None if all rate limited"""
    current_time = datetime.now().timestamp()
    
    for key_id, client in gemini_clients.items():
        status = gemini_key_status[key_id]
        # Check if key is available (not rate limited or cooldown expired)
        if status['available'] or current_time > status['retry_after']:
            gemini_key_status[key_id]['available'] = True
            gemini_key_status[key_id]['retry_after'] = 0
            return client, key_id
    
    return None, None

def mark_key_rate_limited(key_id: str, retry_after: int = 60):
    """Mark a Gemini API key as rate limited"""
    if key_id in gemini_key_status:
        gemini_key_status[key_id]['available'] = False
        gemini_key_status[key_id]['retry_after'] = datetime.now().timestamp() + retry_after
        print(f'⚠️  Key {key_id} rate limited, retry after {retry_after}s')

intents = nextcord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.guild_messages = True
intents.dm_messages = True

bot = commands.Bot(command_prefix='!', intents=intents)

# ═══════════════════════════════════════════════════════════
# DATA STORAGE
# ═══════════════════════════════════════════════════════════
conversation_history: Dict[int, List[dict]] = {}
user_stats: Dict[int, dict] = {}
cooldowns: set = set()

# ═══════════════════════════════════════════════════════════
# PREMIUM UI COMPONENTS
# ═══════════════════════════════════════════════════════════
def create_premium_embed(title: str, description: str, color: int = Config.PREMIUM_COLOR, icon: str = '✨') -> Embed:
    embed = Embed(
        title=f"{icon} {title}",
        description=description,
        color=color,
        timestamp=datetime.now()
    )
    embed.set_footer(
        text=f"{Config.BRAND_NAME} • Powered by Google Gemini",
        icon_url=bot.user.display_avatar.url if bot.user else None
    )
    return embed

def create_loading_embed(text: str = 'Neural AI is thinking...') -> Embed:
    return Embed(
        description=f"🧠 {text}",
        color=Config.INFO_COLOR,
        timestamp=datetime.now()
    )

class ActionButtons(View):
    def __init__(self):
        super().__init__(timeout=None)
        # Add link button manually
        link_btn = Button(
            label="Powered by Gemini",
            style=ButtonStyle.link,
            url="https://ai.google.dev"
        )
        self.add_item(link_btn)
        
    @nextcord.ui.button(label="🔄 Regenerate", style=ButtonStyle.secondary, custom_id="regenerate")
    async def regenerate_button(self, button: Button, interaction: Interaction):
        await interaction.response.send_message(
            embed=create_premium_embed('Coming Soon', 'Regenerate feature will be available in v2.0!', Config.INFO_COLOR, '🔄'),
            ephemeral=True
        )
    
    @nextcord.ui.button(label="📋 Copy", style=ButtonStyle.secondary, custom_id="copy")
    async def copy_button(self, button: Button, interaction: Interaction):
        await interaction.response.send_message(
            embed=create_premium_embed('Copied!', 'Response copied to clipboard (simulated)', Config.SUCCESS_COLOR, '📋'),
            ephemeral=True
        )

# ═══════════════════════════════════════════════════════════
# AI SERVICE
# ═══════════════════════════════════════════════════════════
async def generate_ai_response(user_id: int, message: str, model_type: str = 'flash', use_fallback: bool = False, attempted_keys: list = None) -> dict:
    if attempted_keys is None:
        attempted_keys = []
    
    # Try OpenRouter if fallback mode or no Gemini API
    if use_fallback or not Config.get_gemini_keys():
        if not openrouter_client:
            return {'success': False, 'error': '⚠️ No OpenRouter API key configured. Add OPENROUTER_API_KEY to .env'}
        return await generate_openrouter_response(user_id, message, model_type)
    
    # Get available Gemini client
    gemini_client, key_id = get_available_gemini_client()
    
    # If no keys available, try OpenRouter
    if gemini_client is None:
        print('⚠️ All Gemini keys rate limited, trying OpenRouter...')
        if openrouter_client:
            return await generate_openrouter_response(user_id, message, model_type)
        else:
            return {
                'success': False, 
                'error': '⏱️ All Gemini API keys rate limited.\n\n💡 Wait ~60 seconds for quota reset or add OPENROUTER_API_KEY to .env'
            }
    
    # Try Gemini with current key
    try:
        if user_id not in conversation_history:
            conversation_history[user_id] = []
        
        history = conversation_history[user_id]
        model_name = 'gemini-1.5-pro' if model_type == 'pro' else 'gemini-2.0-flash'
        
        system_prompt = f"You are {Config.BRAND_NAME}, an advanced AI assistant. Be helpful, creative, and engaging. Use emojis occasionally. Respond naturally and conversationally."
        
        # Build chat history as string
        chat_context = f"System: {system_prompt}\n"
        for msg in history[-Config.MAX_HISTORY:]:
            role = "User" if msg['role'] == 'user' else "Assistant"
            chat_context += f"{role}: {msg['content']}\n"
        
        full_prompt = f"{chat_context}User: {message}\nAssistant:"
        
        response = await asyncio.to_thread(
            gemini_client.models.generate_content,
            model=model_name,
            contents=full_prompt,
            config=genai.types.GenerateContentConfig(
                max_output_tokens=2048,
                temperature=0.85,
                top_p=0.95,
                top_k=40
            )
        )
        
        response_text = response.text if response.text else "No response generated."
        
        # Update history
        history.append({'role': 'user', 'content': message, 'timestamp': datetime.now().timestamp()})
        history.append({'role': 'model', 'content': response_text, 'timestamp': datetime.now().timestamp()})
        
        if len(history) > Config.MAX_HISTORY * 2:
            conversation_history[user_id] = history[-Config.MAX_HISTORY * 2:]
        
        # Update stats
        if user_id not in user_stats:
            user_stats[user_id] = {'messages': 0, 'tokens': 0, 'joined': datetime.now().timestamp()}
        user_stats[user_id]['messages'] += 1
        user_stats[user_id]['tokens'] += len(message) + len(response_text)
        
        return {'success': True, 'text': response_text, 'model': f'Gemini {model_name}'}
        
    except Exception as e:
        error_msg = str(e)
        print(f'Gemini Error (key {key_id}): {e}')
        
        # Check if rate limit/quota error
        if '429' in error_msg or 'RESOURCE_EXHAUSTED' in error_msg or 'quota' in error_msg.lower():
            # Mark this key as rate limited
            mark_key_rate_limited(key_id, retry_after=60)
            
            # Try next available key
            attempted_keys.append(key_id)
            if len(attempted_keys) < len(gemini_clients):
                print(f'🔄 Trying next Gemini key... ({len(attempted_keys)}/{len(gemini_clients)} used)')
                return await generate_ai_response(user_id, message, model_type, use_fallback, attempted_keys)
            
            # All keys exhausted, try OpenRouter then Groq
            print('⚠️ All Gemini keys exhausted, trying OpenRouter...')
            if openrouter_client:
                return await generate_openrouter_response(user_id, message, model_type)
            elif groq_client:
                print('⚠️ OpenRouter not available, trying Groq...')
                return await generate_groq_response(user_id, message, model_type)
            else:
                return {
                    'success': False, 
                    'error': f'⏱️ All {len(gemini_clients)} Gemini API keys rate limited.\n\n💡 Wait ~60 seconds for quota reset or add OPENROUTER_API_KEY / GROQ_API_KEY to .env'
                }
        
        return {'success': False, 'error': error_msg}

async def generate_openrouter_response(user_id: int, message: str, model_type: str = 'flash') -> dict:
    """Generate response using OpenRouter (free fallback)"""
    try:
        if user_id not in conversation_history:
            conversation_history[user_id] = []
        
        history = conversation_history[user_id]
        # Use free models on OpenRouter
        model_name = 'meta-llama/llama-3.1-8b-instruct:free' if model_type == 'flash' else 'mistralai/mistral-7b-instruct:free'
        
        # Build messages
        messages = [
            {'role': 'system', 'content': f'You are {Config.BRAND_NAME}, an advanced AI assistant. Be helpful, creative, and engaging. Use emojis occasionally. Respond naturally and conversationally.'}
        ]
        
        # Add history
        for msg in history[-Config.MAX_HISTORY:]:
            role = 'user' if msg['role'] == 'user' else 'assistant'
            messages.append({'role': role, 'content': msg['content']})
        
        # Add current message
        messages.append({'role': 'user', 'content': message})
        
        response = await openrouter_client.chat.completions.create(
            model=model_name,
            messages=messages,
            max_tokens=2048,
            temperature=0.85
        )
        
        response_text = response.choices[0].message.content
        
        # Update history
        history.append({'role': 'user', 'content': message, 'timestamp': datetime.now().timestamp()})
        history.append({'role': 'model', 'content': response_text, 'timestamp': datetime.now().timestamp()})
        
        if len(history) > Config.MAX_HISTORY * 2:
            conversation_history[user_id] = history[-Config.MAX_HISTORY * 2:]
        
        # Update stats
        if user_id not in user_stats:
            user_stats[user_id] = {'messages': 0, 'tokens': 0, 'joined': datetime.now().timestamp()}
        user_stats[user_id]['messages'] += 1
        user_stats[user_id]['tokens'] += len(message) + len(response_text)
        
        # Extract model name for display
        display_model = 'Llama 3.1' if 'llama' in model_name.lower() else 'Mistral 7B'
        
        return {'success': True, 'text': response_text, 'model': f'OpenRouter ({display_model}) 🆓'}
        
    except Exception as e:
        print(f'OpenRouter Error: {e}')
        # Try Groq if OpenRouter fails
        if groq_client:
            print('🔄 Trying Groq as final fallback...')
            return await generate_groq_response(user_id, message, model_type)
        return {'success': False, 'error': f'All AI providers failed. OpenRouter error: {str(e)}'}

async def generate_groq_response(user_id: int, message: str, model_type: str = 'flash') -> dict:
    """Generate response using Groq (1M tokens/day free tier)"""
    try:
        if user_id not in conversation_history:
            conversation_history[user_id] = []
        
        history = conversation_history[user_id]
        # Fast Groq models
        model_name = 'llama-3.1-8b-instant' if model_type == 'flash' else 'llama-3.3-70b-versatile'
        
        # Build messages
        messages = [
            {'role': 'system', 'content': f'You are {Config.BRAND_NAME}, an advanced AI assistant. Be helpful, creative, and engaging. Use emojis occasionally. Respond naturally and conversationally.'}
        ]
        
        # Add history
        for msg in history[-Config.MAX_HISTORY:]:
            role = 'user' if msg['role'] == 'user' else 'assistant'
            messages.append({'role': role, 'content': msg['content']})
        
        # Add current message
        messages.append({'role': 'user', 'content': message})
        
        response = await groq_client.chat.completions.create(
            model=model_name,
            messages=messages,
            max_tokens=2048,
            temperature=0.85
        )
        
        response_text = response.choices[0].message.content
        
        # Update history
        history.append({'role': 'user', 'content': message, 'timestamp': datetime.now().timestamp()})
        history.append({'role': 'model', 'content': response_text, 'timestamp': datetime.now().timestamp()})
        
        if len(history) > Config.MAX_HISTORY * 2:
            conversation_history[user_id] = history[-Config.MAX_HISTORY * 2:]
        
        # Update stats
        if user_id not in user_stats:
            user_stats[user_id] = {'messages': 0, 'tokens': 0, 'joined': datetime.now().timestamp()}
        user_stats[user_id]['messages'] += 1
        user_stats[user_id]['tokens'] += len(message) + len(response_text)
        
        # Extract model name for display
        display_model = 'Llama 3.1' if '8b' in model_name else 'Llama 3.3 70B'
        
        return {'success': True, 'text': response_text, 'model': f'Groq ({display_model}) ⚡'}
        
    except Exception as e:
        print(f'Groq Error: {e}')
        return {'success': False, 'error': f'All AI providers (Gemini, OpenRouter, Groq) failed. Last error: {str(e)}'}

# ═══════════════════════════════════════════════════════════
# RICH RESPONSE FORMATTER
# ═══════════════════════════════════════════════════════════
def create_rich_response_embed(user_name: str, user_avatar: str, question: str, answer: str, model: str, user_id: int) -> Embed:
    """Create a beautifully formatted AI response embed with sections"""
    
    # Detect if response contains structured information (bullet points, numbered lists)
    lines = answer.split('\n')
    has_structure = any(line.strip().startswith(('- ', '* ', '1. ', '2. ', '• ')) for line in lines)
    
    # Create main embed
    embed = Embed(
        title=f"💬 {Config.BRAND_NAME} Response",
        color=Config.PREMIUM_COLOR,
        timestamp=datetime.now()
    )
    
    # Add user question with styling
    embed.add_field(
        name="❓ Soalan Anda",
        value=f"> {question[:500]}{'...' if len(question) > 500 else ''}",
        inline=False
    )
    
    # Format answer - split into sections if it's long or structured
    if len(answer) > 1000 or has_structure:
        # Try to split by natural breaks
        sections = split_into_sections(answer)
        for i, section in enumerate(sections[:3]):  # Max 3 sections
            emoji = ['📌', '📍', '💡'][i] if i < 3 else '•'
            title = f"{emoji} Bahagian {i+1}" if len(sections) > 1 else "🤖 Jawapan"
            embed.add_field(name=title, value=section[:1000], inline=False)
    else:
        embed.add_field(
            name="🤖 Jawapan",
            value=answer[:1000],
            inline=False
        )
    
    # If answer is very long, add continuation indicator
    if len(answer) > 2000:
        embed.add_field(
            name="📄 ...",
            value=f"*{len(answer) - 2000} aksara lagi...*",
            inline=False
        )
    
    # Set author and footer
    embed.set_author(name=user_name, icon_url=user_avatar)
    embed.set_footer(
        text=f"{Config.BRAND_NAME} • {model} • User ID: {user_id}",
        icon_url=bot.user.display_avatar.url if bot.user else None
    )
    
    return embed

def split_into_sections(text: str) -> list:
    """Split long text into logical sections"""
    sections = []
    
    # Try to split by double newlines first
    parts = text.split('\n\n')
    
    current_section = ""
    for part in parts:
        if len(current_section) + len(part) < 950:
            current_section += part + "\n\n"
        else:
            if current_section:
                sections.append(current_section.strip())
            current_section = part + "\n\n"
    
    if current_section:
        sections.append(current_section.strip())
    
    # If still no sections, just split by length
    if not sections:
        for i in range(0, len(text), 950):
            sections.append(text[i:i+950])
    
    return sections

# ═══════════════════════════════════════════════════════════
# TYPING ANIMATION EFFECT
# ═══════════════════════════════════════════════════════════
async def simulate_typing(channel, duration: int = 2000):
    start_time = asyncio.get_event_loop().time()
    while (asyncio.get_event_loop().time() - start_time) * 1000 < duration:
        await channel.trigger_typing()
        await asyncio.sleep(1)

# ═══════════════════════════════════════════════════════════
# RATE LIMITING
# ═══════════════════════════════════════════════════════════
def check_cooldown(user_id: int) -> bool:
    if user_id in cooldowns:
        return True
    cooldowns.add(user_id)
    asyncio.create_task(remove_cooldown(user_id))
    return False

async def remove_cooldown(user_id: int):
    await asyncio.sleep(3)
    cooldowns.discard(user_id)

# ═══════════════════════════════════════════════════════════
# SLASH COMMANDS
# ═══════════════════════════════════════════════════════════
@bot.slash_command(name="chat", description="💬 Chat with AI")
async def chat(
    interaction: Interaction,
    message: str = nextcord.SlashOption(description="Your message", required=True),
    model: str = nextcord.SlashOption(
        description="AI Model",
        required=False,
        choices={
            "🔥 Gemini Flash (Fast)": "flash",
            "🧠 Gemini Pro (Smart)": "pro"
        }
    )
):
    if check_cooldown(interaction.user.id):
        await interaction.response.send_message(
            embed=create_premium_embed('Slow Down!', 'Please wait a moment before sending another message.', Config.ERROR_COLOR, '⏱️'),
            ephemeral=True
        )
        return
    
    model = model or 'flash'
    
    # Send loading embed
    await interaction.response.send_message(embed=create_loading_embed())
    
    # Simulate typing
    await simulate_typing(interaction.channel, 1500)
    
    # Generate response
    result = await generate_ai_response(interaction.user.id, message, model)
    
    if not result['success']:
        await interaction.edit_original_message(
            embed=create_premium_embed('Error', result['error'], Config.ERROR_COLOR, '❌')
        )
        return
    
    # Create rich formatted response embed
    embed = create_rich_response_embed(
        user_name=interaction.user.name,
        user_avatar=interaction.user.display_avatar.url if interaction.user else None,
        question=message,
        answer=result['text'],
        model=result.get('model', 'Gemini Flash'),
        user_id=interaction.user.id
    )
    
    # Send response with action buttons
    await interaction.edit_original_message(embed=embed, view=ActionButtons())
    
    # If user is asking for an image/description, offer to generate
    image_keywords = ['gambar', 'imej', 'image', 'picture', 'photo', 'foto', 'lukis', 'draw', 'cipta', 'create visual']
    if any(keyword in message.lower() for keyword in image_keywords):
        # Send follow-up with image generation suggestion
        suggest_embed = Embed(
            title="🎨 Mahu Hasilkan Gambar?",
            description=f"Saya boleh jelaskan konsep visual untuk: **{message[:50]}...**\n\n"
                        f"Guna command `/imagine` untuk hasilkan deskripsi imej yang terperinci!",
            color=Config.INFO_COLOR
        )
        suggest_embed.add_field(
            name="💡 Contoh",
            value="`/imagine a futuristic city with flying cars at sunset`",
            inline=False
        )
        await interaction.followup.send(embed=suggest_embed, ephemeral=True)

@bot.slash_command(name="clear", description="🗑️ Clear your conversation history")
async def clear(interaction: Interaction):
    conversation_history.pop(interaction.user.id, None)
    await interaction.response.send_message(
        embed=create_premium_embed('Memory Cleared', 'Your conversation history has been wiped clean!', Config.SUCCESS_COLOR, '🗑️'),
        ephemeral=True
    )

@bot.slash_command(name="stats", description="📊 View your AI usage statistics")
async def stats(interaction: Interaction):
    stats_data = user_stats.get(interaction.user.id, {'messages': 0, 'tokens': 0, 'joined': datetime.now().timestamp()})
    
    embed = Embed(
        title='📊 Your AI Statistics',
        color=Config.PREMIUM_COLOR,
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=interaction.user.display_avatar.url)
    embed.add_field(name='💬 Messages', value=str(stats_data['messages']), inline=True)
    embed.add_field(name='🔤 Characters', value=f"{stats_data['tokens']:,}", inline=True)
    joined_time = datetime.fromtimestamp(stats_data['joined'])
    time_ago = f"<t:{int(stats_data['joined'])}:R>"
    embed.add_field(name='📅 Member Since', value=time_ago, inline=True)
    embed.set_footer(text=Config.BRAND_NAME)
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ═══════════════════════════════════════════════════════════
# PREMIUM HELP VIEW WITH PAGINATION
# ═══════════════════════════════════════════════════════════
class HelpView(View):
    def __init__(self, interaction: Interaction):
        super().__init__(timeout=120)
        self.interaction = interaction
        self.current_page = 0
        self.total_pages = 3
    
    async def interaction_check(self, interaction: Interaction) -> bool:
        if interaction.user.id != self.interaction.user.id:
            await interaction.response.send_message(
                "❌ Hanya pemohon boleh guna button ini!", ephemeral=True
            )
            return False
        return True
    
    def get_page_embed(self, page_num: int) -> Embed:
        if page_num == 0:
            return self.get_main_page()
        elif page_num == 1:
            return self.get_commands_page()
        else:
            return self.get_models_page()
    
    def get_main_page(self) -> Embed:
        embed = Embed(
            title=f"📚 {Config.BRAND_NAME} • Buku Panduan",
            description=f"Selamat datang ke **{Config.BRAND_NAME}**\n\n"
                       f"Gunakan button di bawah untuk navigasi antara halaman.",
            color=Config.PREMIUM_COLOR,
            timestamp=datetime.now()
        )
        
        embed.add_field(
            name="📖 Info Sistem",
            value=f"```asciidoc\n"
                  f"Brand    :: {Config.BRAND_NAME}\n"
                  f"Commands :: 6 slash commands\n"
                  f"Models   :: Gemini Flash & Pro\n"
                  f"Fallback :: OpenRouter & Groq\n"
                  f"```",
            inline=False
        )
        
        embed.add_field(
            name="📋 Kandungan",
            value="> **Halaman 2** - Senarai Commands\n"
                  "> **Halaman 3** - Model AI & Info",
            inline=False
        )
        
        embed.add_field(
            name="💡 Tip",
            value="```diff\n"
                  "+ Mention bot untuk chat tanpa command\n"
                  "+ Cooldown 3 saat setiap mesej\n"
                  "+ Sejarah disimpan untuk konteks\n"
                  "```",
            inline=False
        )
        
        embed.set_thumbnail(url=bot.user.display_avatar.url if bot.user else None)
        embed.set_footer(
            text=f"Diminta oleh {self.interaction.user.display_name} • Halaman 1/{self.total_pages}",
            icon_url=self.interaction.user.display_avatar.url if self.interaction.user else None
        )
        return embed
    
    def get_commands_page(self) -> Embed:
        embed = Embed(
            title="⚡ Slash Commands",
            description="Senarai semua commands yang tersedia",
            color=Config.SUCCESS_COLOR,
            timestamp=datetime.now()
        )
        
        commands_list = [
            ("/chat [message] [model]", "💬 Chat dengan AI", "Flash (pantas) / Pro (pintar)"),
            ("/clear", "🗑️ Padam sejarah chat", "Hapus memory perbualan"),
            ("/stats", "📊 Statistik", "Papar penggunaan anda"),
            ("/imagine [prompt] [style]", "🎨 Generate Imej AI", "🆓 PERCUMA - Tiada API key!"),
            ("/restart", "🔄 Restart bot", "Admin sahaja - Restart process"),
            ("/help", "❓ Buku panduan ini", "Navigasi bantuan"),
        ]
        
        for cmd, desc, note in commands_list:
            value = f"> {desc}\n> `💡 {note}`"
            embed.add_field(name=cmd, value=value, inline=False)
        
        embed.set_thumbnail(url=bot.user.display_avatar.url if bot.user else None)
        embed.set_footer(
            text=f"Diminta oleh {self.interaction.user.display_name} • Halaman 2/{self.total_pages}",
            icon_url=self.interaction.user.display_avatar.url if self.interaction.user else None
        )
        return embed
    
    def get_models_page(self) -> Embed:
        embed = Embed(
            title="🧠 Model AI & Fallback",
            description="Sistem backend AI yang digunakan",
            color=Config.INFO_COLOR,
            timestamp=datetime.now()
        )
        
        embed.add_field(
            name="🔥 Gemini Flash",
            value="> Model utama untuk chat biasa\n"
                  "> Pantas dan cekap untuk kebanyakan soalan\n"
                  "> ```Model: gemini-2.0-flash```",
            inline=False
        )
        
        embed.add_field(
            name="🧠 Gemini Pro",
            value="> Model lanjutan untuk tugas kompleks\n"
                  "> Lebih berkuasa untuk analisa mendalam\n"
                  "> ```Model: gemini-1.5-pro```",
            inline=False
        )
        
        embed.add_field(
            name="🔄 Sistem Fallback",
            value="> Jika Gemini limit mencapai:\n"
                  "> 1️⃣ OpenRouter (Llama/Mistral)\n"
                  "> 2️⃣ Groq (Llama 3.1/3.3)\n"
                  "> ```Multi-provider redundancy```",
            inline=False
        )
        
        embed.add_field(
            name="⚙️ Konfigurasi",
            value=f"```asciidoc\n"
                  f"Max History   :: {Config.MAX_HISTORY} mesej\n"
                  f"Cooldown      :: 3 saat\n"
                  f"Max Tokens    :: 2048\n"
                  f"Temperature   :: 0.85\n"
                  f"```",
            inline=False
        )
        
        embed.add_field(
            name="🎨 Image Generation (FREE!)",
            value="> **Provider:** Pollinations AI (100% PERCUMA)\n"
                  "> **Saiz:** 1024x1024 pixels | **Tiada API key!**\n"
                  "> **20 Styles:** Realistic, Anime, Digital, 3D, Fantasy,\n"
                  "> Cyberpunk, Oil, Watercolor, Sketch, Pixel, Steampunk,\n"
                  "> Minimalist, Vintage, Neon, Cinematic, Pop Art,\n"
                  "> Gothic, Pastel, Comic, Renaissance\n"
                  "> ```/imagine [prompt] [style:20 pilihan]```",
            inline=False
        )
        
        embed.set_thumbnail(url=bot.user.display_avatar.url if bot.user else None)
        embed.set_footer(
            text=f"Diminta oleh {self.interaction.user.display_name} • Halaman 3/{self.total_pages}",
            icon_url=self.interaction.user.display_avatar.url if self.interaction.user else None
        )
        return embed
    
    @nextcord.ui.button(label="⏮️", style=ButtonStyle.secondary, custom_id="first")
    async def first_page(self, button: Button, interaction: Interaction):
        self.current_page = 0
        await self.update_message(interaction)
    
    @nextcord.ui.button(label="◀️", style=ButtonStyle.primary, custom_id="prev")
    async def prev_page(self, button: Button, interaction: Interaction):
        self.current_page = max(0, self.current_page - 1)
        await self.update_message(interaction)
    
    @nextcord.ui.button(label="📄 1/3", style=ButtonStyle.secondary, custom_id="page", disabled=True)
    async def page_indicator(self, button: Button, interaction: Interaction):
        pass
    
    @nextcord.ui.button(label="▶️", style=ButtonStyle.primary, custom_id="next")
    async def next_page(self, button: Button, interaction: Interaction):
        self.current_page = min(self.total_pages - 1, self.current_page + 1)
        await self.update_message(interaction)
    
    @nextcord.ui.button(label="⏭️", style=ButtonStyle.secondary, custom_id="last")
    async def last_page(self, button: Button, interaction: Interaction):
        self.current_page = self.total_pages - 1
        await self.update_message(interaction)
    
    async def update_message(self, interaction: Interaction):
        # Update page indicator
        for item in self.children:
            if isinstance(item, Button) and item.custom_id == "page":
                item.label = f"📄 {self.current_page + 1}/{self.total_pages}"
        
        embed = self.get_page_embed(self.current_page)
        await interaction.response.edit_message(embed=embed, view=self)

@bot.slash_command(name="help", description="❓ Show premium help book")
async def help_cmd(interaction: Interaction):
    """Papar buku panduan premium dengan navigasi"""
    view = HelpView(interaction)
    embed = view.get_page_embed(0)
    
    # Update page indicator
    for item in view.children:
        if isinstance(item, Button) and item.custom_id == "page":
            item.label = f"📄 1/{view.total_pages}"
    
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

@bot.slash_command(name="imagine", description="🎨 Generate an image using AI (FREE)")
async def imagine(
    interaction: Interaction,
    prompt: str = nextcord.SlashOption(description="What to imagine (e.g: 'a cat in space')", required=True),
    style: str = nextcord.SlashOption(
        description="Image style - Pilih style menarik!",
        required=False,
        choices={
            "🎨 Realistic": "realistic",
            "🎭 Anime": "anime",
            "🖼️ Digital Art": "digital",
            "✏️ 3D Render": "3d",
            "🌟 Fantasy": "fantasy",
            "🤖 Cyberpunk": "cyberpunk",
            "🎨 Oil Painting": "oil",
            "💧 Watercolor": "watercolor",
            "✏️ Pencil Sketch": "sketch",
            "👾 Pixel Art": "pixel",
            "⚙️ Steampunk": "steampunk",
            "⬜ Minimalist": "minimalist",
            "📷 Vintage/Retro": "vintage",
            "💡 Neon/Glow": "neon",
            "🌅 Cinematic": "cinematic",
            "🎪 Pop Art": "popart",
            "🏮 Gothic/Dark": "gothic",
            "🌸 Pastel/Soft": "pastel",
            "🎬 Comic Book": "comic",
            "🏛️ Renaissance": "renaissance"
        }
    )
):
    """Generate real AI image using Pollinations AI (FREE)"""
    
    if check_cooldown(interaction.user.id):
        await interaction.response.send_message(
            embed=create_premium_embed('Slow Down!', '⏱️ Tunggu sekejap sebelum generate imej lagi!', Config.ERROR_COLOR, '⏱️'),
            ephemeral=True
        )
        return
    
    style = style or "realistic"
    
    # Enhance prompt with style - 20 STYLES TOTAL!
    style_prefixes = {
        "realistic": "photorealistic, highly detailed, 8k, professional photography, lifelike textures",
        "anime": "anime style, manga art, vibrant colors, studio ghibli inspired, cel shading",
        "digital": "digital art, concept art, detailed illustration, vibrant, modern digital painting",
        "3d": "3D render, octane render, blender, cinematic lighting, ray tracing",
        "fantasy": "fantasy art, magical, ethereal, mystical atmosphere, enchanted",
        "cyberpunk": "cyberpunk, neon lights, futuristic city, dystopian, high tech low life, holographic",
        "oil": "oil painting, classical art, rich textures, impasto technique, museum quality",
        "watercolor": "watercolor painting, soft washes, flowing colors, delicate, artistic watercolor",
        "sketch": "pencil sketch, hand drawn, cross hatching, detailed line art, graphite drawing",
        "pixel": "pixel art, retro gaming, 8-bit style, low resolution, nostalgic pixels",
        "steampunk": "steampunk, brass gears, Victorian era, steam powered, copper and bronze",
        "minimalist": "minimalist, clean lines, simple composition, modern art, negative space",
        "vintage": "vintage, retro style, old photograph, 1950s aesthetic, sepia tones",
        "neon": "neon lighting, glowing effects, vibrant glow, fluorescent colors, night scene",
        "cinematic": "cinematic, movie scene, dramatic lighting, film grain, wide angle lens",
        "popart": "pop art, Andy Warhol style, bold colors, comic style, 1960s aesthetic",
        "gothic": "gothic style, dark atmosphere, Victorian gothic, dramatic shadows, haunting",
        "pastel": "pastel colors, soft tones, gentle aesthetic, dreamy atmosphere, light and airy",
        "comic": "comic book style, Marvel/DC style, dynamic action, bold outlines, superhero art",
        "renaissance": "renaissance painting, classical masters, da Vinci style, sfumato technique, museum art"
    }
    
    enhanced_prompt = f"{prompt}, {style_prefixes.get(style, '')}"
    
    # Send initial response
    await interaction.response.send_message(
        embed=create_premium_embed('Generating Image...', f'🎨 Sedang hasilkan: **{prompt}**\n\nStyle: `{style}`\n\nSila tunggu ~5-10 saat...', Config.INFO_COLOR, '🎨')
    )
    
    try:
        # Pollinations AI - FREE image generation, no API key needed!
        # URL encode the prompt
        import urllib.parse
        encoded_prompt = urllib.parse.quote(enhanced_prompt)
        
        # Generate image URL
        image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&seed={interaction.user.id % 10000}"
        
        # Create professional embed with the generated image
        embed = Embed(
            title='🎨 AI Generated Image',
            color=0x9B59B6,  # Premium purple
            timestamp=datetime.now()
        )
        
        # Set thumbnail (user avatar)
        embed.set_thumbnail(url=interaction.user.display_avatar.url if interaction.user else None)
        
        # Add styled fields
        embed.add_field(
            name="📝 Prompt",
            value=f"```{prompt[:100]}{'...' if len(prompt) > 100 else ''}```",
            inline=False
        )
        
        embed.add_field(
            name="🎭 Style",
            value=f"`{style.upper()}`",
            inline=True
        )
        
        embed.add_field(
            name="🎲 Seed",
            value=f"`{interaction.user.id % 10000}`",
            inline=True
        )
        
        embed.add_field(
            name="📐 Resolution",
            value="`1024x1024`",
            inline=True
        )
        
        # Set the generated image
        embed.set_image(url=image_url)
        
        # Professional footer
        embed.set_footer(
            text=f"✨ {Config.BRAND_NAME} • Powered by Pollinations AI • FREE",
            icon_url=bot.user.display_avatar.url if bot.user else None
        )
        
        # Author info
        embed.set_author(
            name=f"Generated by {interaction.user.display_name}",
            icon_url=interaction.user.display_avatar.url if interaction.user else None
        )
        
        # Add action buttons
        class ImageButtons(View):
            def __init__(self, image_url: str, prompt: str, enhanced: str, style_name: str, user_name: str, user_avatar: str):
                super().__init__(timeout=180)
                self.image_url = image_url
                self.prompt = prompt
                self.enhanced = enhanced
                self.style = style_name
                self.user_name = user_name
                self.user_avatar = user_avatar
                self.current_seed = int(user_avatar.split('/')[-2]) % 10000 if '/' in user_avatar else 1234
            
            @nextcord.ui.button(label="🔄 Regenerate", style=ButtonStyle.primary, custom_id="regen_img")
            async def regenerate(self, button: Button, interaction: Interaction):
                # Generate new seed
                import random
                import urllib.parse
                new_seed = random.randint(1, 9999)
                new_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(self.enhanced)}?width=1024&height=1024&nologo=true&seed={new_seed}"
                
                # Create new professional embed
                new_embed = Embed(
                    title='🎨 AI Generated Image',
                    color=0x9B59B6,
                    timestamp=datetime.now()
                )
                
                new_embed.set_thumbnail(url=self.user_avatar)
                new_embed.add_field(
                    name="📝 Prompt",
                    value=f"```{self.prompt[:100]}{'...' if len(self.prompt) > 100 else ''}```",
                    inline=False
                )
                new_embed.add_field(name="🎭 Style", value=f"`{self.style.upper()}`", inline=True)
                new_embed.add_field(name="🎲 Seed", value=f"`{new_seed}`", inline=True)
                new_embed.add_field(name="📐 Resolution", value="`1024x1024`", inline=True)
                new_embed.set_image(url=new_url)
                new_embed.set_footer(
                    text=f"✨ {Config.BRAND_NAME} • Powered by Pollinations AI • Seed: {new_seed}",
                    icon_url=bot.user.display_avatar.url if bot.user else None
                )
                new_embed.set_author(
                    name=f"Generated by {self.user_name}",
                    icon_url=self.user_avatar
                )
                
                await interaction.response.edit_message(embed=new_embed)
            
            @nextcord.ui.button(label="📋 Copy Prompt", style=ButtonStyle.secondary, custom_id="copy_prompt")
            async def copy_prompt(self, button: Button, interaction: Interaction):
                await interaction.response.send_message(
                    f"📋 **Prompt:** `{self.prompt}`\n\n**Style:** `{self.style}`",
                    ephemeral=True
                )
        
        await interaction.edit_original_message(
            embed=embed,
            view=ImageButtons(
                image_url, 
                prompt, 
                enhanced_prompt, 
                style,
                interaction.user.display_name,
                interaction.user.display_avatar.url if interaction.user else None
            )
        )
        
    except Exception as e:
        print(f'Image generation error: {e}')
        await interaction.edit_original_message(
            embed=create_premium_embed('Error', f'❌ Gagal generate imej: {str(e)}\n\nCuba prompt yang lebih mudah!', Config.ERROR_COLOR, '❌')
        )

# ═══════════════════════════════════════════════════════════
# EVENTS
# ═══════════════════════════════════════════════════════════
@bot.event
async def on_ready():
    print(f'✨ {Config.BRAND_NAME} Online as {bot.user}')
    
    # Set premium presence
    await bot.change_presence(
        activity=nextcord.Game('/chat • Neural AI'),
        status=nextcord.Status.online
    )

@bot.event
async def on_message(message):
    # Legacy mention support
    if message.author.bot:
        return
    
    if bot.user.mentioned_in(message):
        user_message = message.content.replace(f'<@!{bot.user.id}>', '').replace(f'<@{bot.user.id}>', '').strip()
        if not user_message:
            user_message = 'Hello!'
        
        # Cooldown check
        if check_cooldown(message.author.id):
            return
        
        # Premium typing effect
        await simulate_typing(message.channel, 2000)
        
        result = await generate_ai_response(message.author.id, user_message)
        
        if not result['success']:
            await message.reply(embed=create_premium_embed('Error', result['error'], Config.ERROR_COLOR, '❌'))
            return
        
        # Create rich formatted response embed
        embed = create_rich_response_embed(
            user_name=message.author.name,
            user_avatar=message.author.display_avatar.url if message.author else None,
            question=user_message,
            answer=result['text'],
            model=result.get('model', 'Gemini Flash'),
            user_id=message.author.id
        )
        
        await message.reply(embed=embed, view=ActionButtons())
    
    await bot.process_commands(message)

@bot.event
async def on_error(event, *args, **kwargs):
    print(f'Client Error in {event}: {args}, {kwargs}')

# ═══════════════════════════════════════════════════════════
# RESTART COMMAND
# ═══════════════════════════════════════════════════════════
@bot.slash_command(name="restart", description="🔄 Restart the bot (Admin only)")
async def restart_bot(interaction: Interaction):
    """Restart the bot - Admin only"""
    # Check if user is admin (you can change this to check specific role or guild owner)
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            embed=create_premium_embed('Access Denied', '❌ Anda perlu kebenaran Administrator untuk menggunakan command ini!', Config.ERROR_COLOR, '🔒'),
            ephemeral=True
        )
        return
    
    embed = Embed(
        title='🔄 Restarting Bot',
        description='Bot sedang di-restart...\nSila tunggu sebentar.',
        color=0xf59e0b,
        timestamp=datetime.now()
    )
    embed.set_footer(text=f'Dilakukan oleh: {interaction.user.name}')
    await interaction.response.send_message(embed=embed, ephemeral=True)
    
    print(f'[RESTART] Bot di-restart oleh {interaction.user.name} (ID: {interaction.user.id})')
    
    # Small delay to let the message send
    await asyncio.sleep(2)
    
    # Restart the bot process
    await bot.close()
    os.execl(sys.executable, sys.executable, *sys.argv)

# ═══════════════════════════════════════════════════════════
# START
# ═══════════════════════════════════════════════════════════
if __name__ == '__main__':
    try:
        bot.run(Config.DISCORD_TOKEN)
    except Exception as e:
        print(f'Failed to start bot: {e}')
