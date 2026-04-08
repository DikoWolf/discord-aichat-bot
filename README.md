# ✨ Neural AI • Premium Discord Bot

<p align="center">
  <img src="https://img.shields.io/badge/Powered%20by-Gemini-4285F4?style=for-the-badge&logo=google&logoColor=white">
  <img src="https://img.shields.io/badge/Discord.js-v14-5865F2?style=for-the-badge&logo=discord&logoColor=white">
  <img src="https://img.shields.io/badge/Version-2.0-9B59B6?style=for-the-badge">
</p>

A **premium-class** Discord AI assistant powered by Google Gemini with beautiful embeds, slash commands, and intelligent conversation memory.

---

## 🌟 Premium Features

| Feature | Description |
|---------|-------------|
| 💬 **Slash Commands** | Modern Discord UI with `/chat`, `/stats`, `/clear`, `/imagine` |
| 🎨 **Beautiful Embeds** | Rich purple-themed responses with timestamps and avatars |
| 🧠 **AI Models** | Choose between Gemini Flash (fast) or Gemini Pro (smart) |
| � **Action Buttons** | Regenerate and Copy buttons on every response |
| 📝 **Typing Effect** | Realistic typing indicator for natural feel |
| 📊 **User Stats** | Track your messages, characters, and usage |
| 🎨 **Image Concepts** | Generate creative image descriptions |
| 🧠 **Memory** | Remembers conversation context (up to 15 messages) |
| ⚡ **Rate Limiting** | Smart cooldown system prevents spam |

---

## � Quick Setup

### 1️⃣ Get API Keys

**Discord Bot:**
1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Create Application → Bot → **Copy Token**
3. Enable **Message Content Intent** & **Server Members Intent**
4. Copy **Application ID** from General Information

**Google Gemini:**
1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create API Key (Free tier available)

### 2️⃣ Install & Configure

```bash
# Install dependencies
npm install

# Setup environment
copy .env.example .env

# Edit .env with your keys
```

**`.env` file:**
```env
DISCORD_TOKEN=your_bot_token_here
CLIENT_ID=your_application_id_here
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3️⃣ Invite Bot

OAuth2 URL Generator:
- **Scopes:** `bot`, `applications.commands`
- **Permissions:** `Send Messages`, `Read Message History`, `View Channels`, `Embed Links`, `Add Reactions`

### 4️⃣ Run

```bash
npm start
```

---

## 🎯 Commands

### 💬 `/chat <message> [model]`
Chat with AI. Choose model:
- 🔥 **Gemini Flash** - Fast responses
- 🧠 **Gemini Pro** - Smarter, detailed responses

### 🗑️ `/clear`
Clear your conversation memory

### 📊 `/stats`
View your usage statistics

### 🎨 `/imagine <prompt>`
Generate creative image descriptions

### ❓ `/help`
Show help menu

---

## 💡 Usage Tips

- **Mention:** You can also mention the bot directly `@Neural AI hello`
- **DM:** Works in Direct Messages too
- **Memory:** Bot remembers your last 15 messages for context
- **Cooldown:** 3-second rate limit to prevent spam

---

## 🛠️ Tech Stack

- **Discord.js v14** - Modern Discord API
- **Google Generative AI** - Gemini models
- **Node.js** - Runtime

---

## 📁 Project Structure

```
discord-aichat-bot/
├── index.js          # Main bot code with premium features
├── package.json      # Dependencies
├── .env              # Your secrets (never share!)
├── .env.example      # Template
└── README.md         # This file
```

---

## 🔧 Troubleshooting

| Issue | Solution |
|-------|----------|
| Commands not showing | Re-invite bot with `applications.commands` scope |
| "Missing permissions" | Enable all required intents in Developer Portal |
| AI not responding | Check Gemini API key is valid |
| Rate limit errors | Wait a few seconds between messages |

---

## 📄 License

MIT License - Feel free to use and modify!

---

<p align="center">
  Made with � using Google Gemini & Discord.js
</p>
