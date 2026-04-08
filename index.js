require('dotenv').config();
const {
    Client,
    GatewayIntentBits,
    Events,
    Partials,
    EmbedBuilder,
    ActionRowBuilder,
    ButtonBuilder,
    ButtonStyle,
    ActivityType,
    SlashCommandBuilder,
    Routes,
    REST
} = require('discord.js');
const { GoogleGenerativeAI } = require('@google/generative-ai');

// ═══════════════════════════════════════════════════════════
// PREMIUM CONFIGURATION
// ═══════════════════════════════════════════════════════════
const CONFIG = {
    DISCORD_TOKEN: process.env.DISCORD_TOKEN,
    GEMINI_API_KEY: process.env.GEMINI_API_KEY,
    CLIENT_ID: process.env.CLIENT_ID,
    PREMIUM_COLOR: 0x9B59B6,
    SUCCESS_COLOR: 0x2ECC71,
    ERROR_COLOR: 0xE74C3C,
    INFO_COLOR: 0x3498DB,
    MAX_HISTORY: 15,
    TYPING_SPEED: 100,
    BRAND_NAME: 'Neural AI'
};

// Validation
if (!CONFIG.DISCORD_TOKEN || !CONFIG.GEMINI_API_KEY) {
    console.error('❌ Missing required environment variables');
    process.exit(1);
}

// ═══════════════════════════════════════════════════════════
// INITIALIZE SERVICES
// ═══════════════════════════════════════════════════════════
const genAI = new GoogleGenerativeAI(CONFIG.GEMINI_API_KEY);

const client = new Client({
    intents: [
        GatewayIntentBits.Guilds,
        GatewayIntentBits.GuildMessages,
        GatewayIntentBits.MessageContent,
        GatewayIntentBits.DirectMessages
    ],
    partials: [Partials.Channel, Partials.Message]
});

// ═══════════════════════════════════════════════════════════
// DATA STORAGE
// ═══════════════════════════════════════════════════════════
const conversationHistory = new Map();
const userStats = new Map();
const cooldowns = new Set();

// ═══════════════════════════════════════════════════════════
// SLASH COMMANDS DEFINITION
// ═══════════════════════════════════════════════════════════
const commands = [
    new SlashCommandBuilder()
        .setName('chat')
        .setDescription('💬 Chat with AI')
        .addStringOption(option =>
            option.setName('message')
                .setDescription('Your message')
                .setRequired(true))
        .addStringOption(option =>
            option.setName('model')
                .setDescription('AI Model')
                .setRequired(false)
                .addChoices(
                    { name: '🔥 Gemini Flash (Fast)', value: 'flash' },
                    { name: '🧠 Gemini Pro (Smart)', value: 'pro' }
                )),

    new SlashCommandBuilder()
        .setName('clear')
        .setDescription('🗑️ Clear your conversation history'),

    new SlashCommandBuilder()
        .setName('stats')
        .setDescription('📊 View your AI usage statistics'),

    new SlashCommandBuilder()
        .setName('help')
        .setDescription('❓ Show help menu'),

    new SlashCommandBuilder()
        .setName('imagine')
        .setDescription('🎨 Generate an image description')
        .addStringOption(option =>
            option.setName('prompt')
                .setDescription('What to imagine')
                .setRequired(true))
];

// ═══════════════════════════════════════════════════════════
// PREMIUM UI COMPONENTS
// ═══════════════════════════════════════════════════════════
function createPremiumEmbed(title, description, color = CONFIG.PREMIUM_COLOR, icon = '✨') {
    return new EmbedBuilder()
        .setColor(color)
        .setTitle(`${icon} ${title}`)
        .setDescription(description)
        .setTimestamp()
        .setFooter({
            text: `${CONFIG.BRAND_NAME} • Powered by Google Gemini`,
            iconURL: client.user?.displayAvatarURL() || undefined
        });
}

function createLoadingEmbed(text = 'Neural AI is thinking...') {
    return new EmbedBuilder()
        .setColor(CONFIG.INFO_COLOR)
        .setDescription(`🧠 ${text}`)
        .setTimestamp();
}

function createActionButtons() {
    return new ActionRowBuilder()
        .addComponents(
            new ButtonBuilder()
                .setCustomId('regenerate')
                .setLabel('🔄 Regenerate')
                .setStyle(ButtonStyle.Secondary),
            new ButtonBuilder()
                .setCustomId('copy')
                .setLabel('📋 Copy')
                .setStyle(ButtonStyle.Secondary),
            new ButtonBuilder()
                .setURL('https://ai.google.dev')
                .setLabel('Powered by Gemini')
                .setStyle(ButtonStyle.Link)
        );
}

// ═══════════════════════════════════════════════════════════
// AI SERVICE
// ═══════════════════════════════════════════════════════════
async function generateAIResponse(userId, message, modelType = 'flash') {
    try {
        if (!conversationHistory.has(userId)) {
            conversationHistory.set(userId, []);
        }

        const history = conversationHistory.get(userId);
        const modelName = modelType === 'pro' ? 'gemini-1.5-pro' : 'gemini-2.0-flash-exp';

        const model = genAI.getGenerativeModel({
            model: modelName,
            safetySettings: [
                { category: 'HARM_CATEGORY_HARASSMENT', threshold: 'BLOCK_ONLY_HIGH' },
                { category: 'HARM_CATEGORY_HATE_SPEECH', threshold: 'BLOCK_ONLY_HIGH' },
                { category: 'HARM_CATEGORY_SEXUALLY_EXPLICIT', threshold: 'BLOCK_ONLY_HIGH' },
                { category: 'HARM_CATEGORY_DANGEROUS_CONTENT', threshold: 'BLOCK_ONLY_HIGH' }
            ]
        });

        const systemPrompt = `You are ${CONFIG.BRAND_NAME}, an advanced AI assistant. Be helpful, creative, and engaging. Use emojis occasionally. Respond naturally and conversationally.`;

        const chat = model.startChat({
            history: [
                { role: 'user', parts: [{ text: systemPrompt }] },
                { role: 'model', parts: [{ text: 'Understood! I will be helpful and engaging.' }] },
                ...history.map(msg => ({
                    role: msg.role,
                    parts: [{ text: msg.content }]
                }))
            ],
            generationConfig: {
                maxOutputTokens: 2048,
                temperature: 0.85,
                topP: 0.95,
                topK: 40
            }
        });

        const result = await chat.sendMessage(message);
        const response = result.response.text();

        // Update history
        history.push({ role: 'user', content: message, timestamp: Date.now() });
        history.push({ role: 'model', content: response, timestamp: Date.now() });

        if (history.length > CONFIG.MAX_HISTORY * 2) {
            conversationHistory.set(userId, history.slice(-CONFIG.MAX_HISTORY * 2));
        }

        // Update stats
        if (!userStats.has(userId)) {
            userStats.set(userId, { messages: 0, tokens: 0, joined: Date.now() });
        }
        const stats = userStats.get(userId);
        stats.messages++;
        stats.tokens += message.length + response.length;

        return { success: true, text: response, model: modelName };
    } catch (error) {
        console.error('AI Error:', error);
        return { success: false, error: error.message };
    }
}

// ═══════════════════════════════════════════════════════════
// TYPING ANIMATION EFFECT
// ═══════════════════════════════════════════════════════════
async function simulateTyping(channel, duration = 2000) {
    const startTime = Date.now();
    while (Date.now() - startTime < duration) {
        await channel.sendTyping();
        await new Promise(resolve => setTimeout(resolve, 1000));
    }
}

// ═══════════════════════════════════════════════════════════
// RATE LIMITING
// ═══════════════════════════════════════════════════════════
function checkCooldown(userId) {
    if (cooldowns.has(userId)) return true;
    cooldowns.add(userId);
    setTimeout(() => cooldowns.delete(userId), 3000);
    return false;
}

// ═══════════════════════════════════════════════════════════
// COMMAND HANDLERS
// ═══════════════════════════════════════════════════════════
async function handleChat(interaction) {
    if (checkCooldown(interaction.user.id)) {
        return interaction.reply({
            embeds: [createPremiumEmbed('Slow Down!', 'Please wait a moment before sending another message.', CONFIG.ERROR_COLOR, '⏱️')],
            ephemeral: true
        });
    }

    const message = interaction.options.getString('message');
    const model = interaction.options.getString('model') || 'flash';

    // Send loading embed
    const loadingEmbed = createLoadingEmbed();
    await interaction.reply({ embeds: [loadingEmbed] });

    // Simulate typing
    await simulateTyping(interaction.channel, 1500);

    // Generate response
    const result = await generateAIResponse(interaction.user.id, message, model);

    if (!result.success) {
        return interaction.editReply({
            embeds: [createPremiumEmbed('Error', result.error, CONFIG.ERROR_COLOR, '❌')]
        });
    }

    // Create premium response embed
    const responseEmbed = new EmbedBuilder()
        .setColor(CONFIG.PREMIUM_COLOR)
        .setAuthor({
            name: interaction.user.username,
            iconURL: interaction.user.displayAvatarURL()
        })
        .addFields(
            { name: '💭 Your Message', value: message.substring(0, 1000) || '...', inline: false },
            { name: '🤖 AI Response', value: result.text.substring(0, 1000) || '...', inline: false }
        )
        .setTimestamp()
        .setFooter({
            text: `${CONFIG.BRAND_NAME} • ${model === 'pro' ? 'Gemini Pro' : 'Gemini Flash'}`,
            iconURL: client.user.displayAvatarURL()
        });

    // If response is long, add continuation
    if (result.text.length > 1000) {
        responseEmbed.addFields({
            name: '...',
            value: result.text.substring(1000, 2000) || '...'
        });
    }

    await interaction.editReply({
        embeds: [responseEmbed],
        components: [createActionButtons()]
    });
}

async function handleClear(interaction) {
    conversationHistory.delete(interaction.user.id);
    await interaction.reply({
        embeds: [createPremiumEmbed('Memory Cleared', 'Your conversation history has been wiped clean!', CONFIG.SUCCESS_COLOR, '🗑️')],
        ephemeral: true
    });
}

async function handleStats(interaction) {
    const stats = userStats.get(interaction.user.id) || { messages: 0, tokens: 0, joined: Date.now() };

    const embed = new EmbedBuilder()
        .setColor(CONFIG.PREMIUM_COLOR)
        .setTitle('📊 Your AI Statistics')
        .setThumbnail(interaction.user.displayAvatarURL())
        .addFields(
            { name: '💬 Messages', value: `${stats.messages}`, inline: true },
            { name: '🔤 Characters', value: `${stats.tokens.toLocaleString()}`, inline: true },
            { name: '📅 Member Since', value: `<t:${Math.floor(stats.joined / 1000)}:R>`, inline: true }
        )
        .setTimestamp()
        .setFooter({ text: CONFIG.BRAND_NAME });

    await interaction.reply({ embeds: [embed], ephemeral: true });
}

async function handleHelp(interaction) {
    const embed = new EmbedBuilder()
        .setColor(CONFIG.PREMIUM_COLOR)
        .setTitle(`${CONFIG.BRAND_NAME} • Premium AI Assistant`)
        .setDescription('Your intelligent companion powered by Google Gemini')
        .setThumbnail(client.user.displayAvatarURL())
        .addFields(
            { name: '/chat [message] [model]', value: '💬 Start a conversation with AI\nModels: Flash (fast) or Pro (smart)', inline: false },
            { name: '/clear', value: '🗑️ Clear your conversation history', inline: true },
            { name: '/stats', value: '📊 View your usage statistics', inline: true },
            { name: '/imagine [prompt]', value: '🎨 Generate creative image descriptions', inline: false }
        )
        .setTimestamp()
        .setFooter({ text: 'Tip: You can also mention the bot directly to chat!' });

    await interaction.reply({ embeds: [embed], ephemeral: true });
}

async function handleImagine(interaction) {
    const prompt = interaction.options.getString('prompt');
    await interaction.deferReply();

    const imaginePrompt = `Create a vivid, detailed description of an image based on: "${prompt}". Describe it as if for an AI image generator. Be creative and artistic.`;
    const result = await generateAIResponse(interaction.user.id, imaginePrompt, 'pro');

    if (!result.success) {
        return interaction.editReply({
            embeds: [createPremiumEmbed('Error', result.error, CONFIG.ERROR_COLOR, '❌')]
        });
    }

    const embed = new EmbedBuilder()
        .setColor(CONFIG.PREMIUM_COLOR)
        .setTitle('🎨 Image Concept')
        .setDescription(result.text)
        .setTimestamp()
        .setFooter({ text: `Prompt: ${prompt.substring(0, 50)}...` });

    await interaction.editReply({ embeds: [embed] });
}

// ═══════════════════════════════════════════════════════════
// EVENTS
// ═══════════════════════════════════════════════════════════
client.once(Events.ClientReady, async () => {
    console.log(`✨ ${CONFIG.BRAND_NAME} Online as ${client.user.tag}`);

    // Set premium presence
    client.user.setPresence({
        activities: [{
            name: '/chat • Neural AI',
            type: ActivityType.Playing
        }],
        status: 'online'
    });

    // Register slash commands
    try {
        const rest = new REST({ version: '10' }).setToken(CONFIG.DISCORD_TOKEN);
        await rest.put(
            Routes.applicationCommands(CONFIG.CLIENT_ID || client.user.id),
            { body: commands.map(cmd => cmd.toJSON()) }
        );
        console.log('🚀 Slash commands registered');
    } catch (error) {
        console.error('Command registration failed:', error);
    }
});

client.on(Events.InteractionCreate, async (interaction) => {
    if (!interaction.isChatInputCommand()) return;

    try {
        switch (interaction.commandName) {
            case 'chat': await handleChat(interaction); break;
            case 'clear': await handleClear(interaction); break;
            case 'stats': await handleStats(interaction); break;
            case 'help': await handleHelp(interaction); break;
            case 'imagine': await handleImagine(interaction); break;
        }
    } catch (error) {
        console.error('Command error:', error);
        await interaction.reply({
            embeds: [createPremiumEmbed('Error', 'Something went wrong!', CONFIG.ERROR_COLOR, '❌')],
            ephemeral: true
        });
    }
});

// Legacy mention support
client.on(Events.MessageCreate, async (message) => {
    if (message.author.bot) return;

    const isMentioned = message.mentions.has(client.user);
    if (!isMentioned) return;

    let userMessage = message.content.replace(new RegExp(`<@!?${client.user.id}>`, 'g'), '').trim();
    if (!userMessage) userMessage = 'Hello!';

    // Cooldown check
    if (checkCooldown(message.author.id)) return;

    // Premium typing effect
    await simulateTyping(message.channel, 2000);

    const result = await generateAIResponse(message.author.id, userMessage);

    if (!result.success) {
        return message.reply({
            embeds: [createPremiumEmbed('Error', result.error, CONFIG.ERROR_COLOR, '❌')]
        });
    }

    const embed = new EmbedBuilder()
        .setColor(CONFIG.PREMIUM_COLOR)
        .setDescription(result.text.substring(0, 4000))
        .setTimestamp()
        .setFooter({ text: CONFIG.BRAND_NAME });

    await message.reply({ embeds: [embed], components: [createActionButtons()] });
});

// Button interactions
client.on(Events.InteractionCreate, async (interaction) => {
    if (!interaction.isButton()) return;

    if (interaction.customId === 'regenerate') {
        await interaction.reply({
            embeds: [createPremiumEmbed('Coming Soon', 'Regenerate feature will be available in v2.0!', CONFIG.INFO_COLOR, '🔄')],
            ephemeral: true
        });
    } else if (interaction.customId === 'copy') {
        await interaction.reply({
            embeds: [createPremiumEmbed('Copied!', 'Response copied to clipboard (simulated)', CONFIG.SUCCESS_COLOR, '📋')],
            ephemeral: true
        });
    }
});

// Error handling
client.on(Events.Error, (error) => console.error('Client Error:', error));
process.on('unhandledRejection', (error) => console.error('Unhandled:', error));

// Start
client.login(CONFIG.DISCORD_TOKEN);
