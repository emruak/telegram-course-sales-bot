import os
import csv
import logging
import requests
import aiohttp
import logging
from functools import wraps
from datetime import datetime, timedelta
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    
)
from dotenv import load_dotenv

load_dotenv('tg.env')

BOT_TOKEN = os.getenv('BOT_TOKEN')

CSV_FILE = 'transactions.csv'
HASHES_FILE = 'used_hashes.txt'


# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===== CONSTANTS =====
CRYPTO_ADDRESSES = {
    'SOL': 'YOUR_SOL_ADDRESS',
    'ETH': 'YOUR_ETH_ADDRESS',
    'BNB': 'YOUR_BNB_ADDRESS',
}

BLOCKCHAIN_EXPLORERS = {
    'SOL': 'https://solscan.io/tx/',
    'ETH': 'https://etherscan.io/tx/',
    'BNB': 'https://bscscan.com/tx/',
}

GENERIC_WARNING = """
⚠️ *Payment Instructions*

Send approximately ${price} worth of {currency} to:
```{address}```

*Requirements:*
1. Use a unique transaction for each purchase.
2. Account for network fees.
3. Submit the transaction hash for verification.

The bot checks for duplicate hashes and compares the payment amount against current market prices.

Verify your transaction on {explorer}
"""

TERMS_MESSAGE = """
*Terms & Conditions*

1. *No refunds* - All sales are final.
2. *Distribution* - Unauthorized resale or redistribution is prohibited.
3. *Copyright* - All materials © 2025 OpusFortisHQ.
4. *Privacy* - Transaction records include the Telegram username and user ID, purchase details, date and transaction hash.

By purchasing, you agree to these terms.
"""

PRODUCTS = {
    'individual': {
        'marketing': {'name': 'Marketing Freelancers Prompts', 'price': 10.00},
        'crypto':    {'name': 'Crypto Developer Pack',          'price': 10.00},
        'student':   {'name': 'Student Productivity Prompts',    'price': 10.00},
    },
    'bundles': {
        'bundle1': {'name': '3-Pack Bundle',    'price': 15.00, 'save': '43%'},
        'bundle2': {'name': 'Complete Suite',  'price': 25.00, 'save': '44%'},
    },
    'coming_soon': {
        'notion': {'name': 'Notion Hustlers Pack', 'price': 20.00, 'status': '🚧 Coming Soon'},
    },
}

# Conversation states
MAIN_MENU, PRODUCT_SELECTION, PAYMENT_METHOD, PAYMENT_CONFIRMATION = range(4)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Main menu entry point. Replies either on message or callback."""
    # Handle both /start messages and Back callbacks.
    if update.callback_query:
        await update.callback_query.answer()
        target = update.callback_query.message
    else:
        target = update.message

    keyboard = [
        [InlineKeyboardButton("Individual Packs", callback_data='category_individual')],
        [InlineKeyboardButton("Bundles",            callback_data='category_bundles')],
        [InlineKeyboardButton("🚧 Coming Soon",       callback_data='category_soon')],
    ]
    await target.reply_text(
        "*Crypto Prompt Store*\n\n"
        "Individual Packs ($10 each)\n"
        "Bundles (Save up to 44%)\n"
        "Coming Soon Products\n\n"
        "*Purchase Limits:*\n"
        "5 verification attempts per 6 hours.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown',
    )
    return MAIN_MENU


async def handle_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle category selection"""
    query = update.callback_query
    await query.answer()
    category = query.data.split('_', 1)[1]

    if category == 'individual':
        products = PRODUCTS['individual']; text = "*Individual Packs*"
    elif category == 'bundles':
        products = PRODUCTS['bundles'];    text = "*Bundle Deals*"
    else:  # soon
        products = PRODUCTS['coming_soon'];text = "🚧 *Coming Soon*"

    # remember for “back” button
    context.user_data['last_category'] = category

    buttons = [
        [InlineKeyboardButton(f"{p['name']} - ${p['price']} {p.get('status','')}",
                              callback_data=f"product_{pid}")]
        for pid,p in products.items()
    ]
    buttons.append([InlineKeyboardButton("⬅ Back", callback_data='back_main')])

    await query.edit_message_text(text + "\n\nSelect an option:",
                                  reply_markup=InlineKeyboardMarkup(buttons),
                                  parse_mode='Markdown')
    return PRODUCT_SELECTION


async def handle_product(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle product choice (Sol or Eth only now)."""
    query = update.callback_query
    await query.answer()
    pid = query.data.split('_', 1)[1]

    if pid in PRODUCTS['individual']:
        context.user_data['product'] = PRODUCTS['individual'][pid]
    else:
        context.user_data['product'] = PRODUCTS['bundles'][pid]

    keyboard = [
        [InlineKeyboardButton("Solana (SOL)",    callback_data='pay_SOL')],
        [InlineKeyboardButton("Ethereum (ETH)",  callback_data='pay_ETH')],
        [InlineKeyboardButton("Binance (BNB)",   callback_data='pay_BNB')],
        [InlineKeyboardButton("⬅ Back",          callback_data='back_products')],
    ]
    prod = context.user_data['product']
    await query.edit_message_text(
        f"*Payment for {prod['name']}*\n\n"
        f"Total: ${prod['price']}\nSelect payment method:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown',
    )
    return PAYMENT_METHOD


async def handle_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Show the generic SOL/ETH warning and buttons."""
    query = update.callback_query
    await query.answer()
    currency = query.data.split('_', 1)[1]
    
    # ===== SECURITY INITIALIZATION =====
    context.user_data.update({
        'payment_method': currency,
        'payment_start': datetime.now(),  # Timer starts NOW
        'warned': False,                 # For 10-minute warning
        'attempts': context.user_data.get('attempts', 0) + 1
    })
    
    # Clear previous transaction data to prevent conflicts
    context.user_data.pop('tx_hash', None)
    
    prod = context.user_data['product']
    
        # Add limits to payment instructions
    payment_instructions = (
        GENERIC_WARNING + 
        "\n\n*Verification limit:* 5 attempts per 6 hours."
    )
    
    await query.edit_message_text(
        payment_instructions.format(
            currency=currency,
            address=CRYPTO_ADDRESSES[currency],
            price=prod['price'],
            explorer=BLOCKCHAIN_EXPLORERS[currency],
        ),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Payment Sent", callback_data=f'confirm_{currency.lower()}')],
            [InlineKeyboardButton("❌ Cancel",       callback_data='cancel_payment')]
        ]),
        parse_mode='Markdown',
    )
    return PAYMENT_CONFIRMATION


async def confirm_sol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await update.callback_query.message.reply_text("Please enter your SOL transaction hash.")
    return PAYMENT_CONFIRMATION


async def confirm_eth(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await update.callback_query.message.reply_text("Please enter your ETH transaction hash.")
    return PAYMENT_CONFIRMATION

async def confirm_bnb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await update.callback_query.message.reply_text("Please enter your BNB transaction hash.")
    return PAYMENT_CONFIRMATION


async def is_hash_used(tx_hash: str) -> bool:
    """Check if transaction hash exists in records"""
    # Check CSV file
    if os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if 'tx_hash' in row and row['tx_hash'].lower() == tx_hash.lower():
                    return True
    
    # Check hashes file
    if os.path.exists(HASHES_FILE):
        with open(HASHES_FILE, mode='r', encoding='utf-8') as f:
            for line in f:
                if line.strip().lower() == tx_hash.lower():
                    return True
    return False


async def get_crypto_price(currency: str) -> float:
    """Get current crypto price in USD"""
    try:
        if currency == 'BNB':
            url = "https://api.binance.com/api/v3/ticker/price?symbol=BNBUSDT"
        elif currency == 'ETH':
            url = "https://api.binance.com/api/v3/ticker/price?symbol=ETHUSDT"
        elif currency == 'SOL':
            url = "https://api.binance.com/api/v3/ticker/price?symbol=SOLUSDT"
        
        response = requests.get(url).json()
        return float(response['price'])
    except Exception as e:
        logger.error(f"Failed to get {currency} price: {e}")
        return 0  # Fallback to prevent crashes

async def verify_transaction(tx_hash: str, currency: str, usd_amount: float) -> bool:
    currency = currency.upper()
    expected_address = CRYPTO_ADDRESSES.get(currency, '').lower()

    # Get current crypto price
    crypto_price = await get_crypto_price(currency)
    if not crypto_price:
        return False  # Couldn't fetch price
    logger.info(f"[BNB] fetched price from Binance: {crypto_price} USD per BNB")

        
    expected_crypto_amount = usd_amount / crypto_price

    if currency in ['ETH', 'BNB']:
        chain_ids = {'ETH': '1', 'BNB': '56'}
        chain_id = chain_ids[currency]
        etherscan_key = os.getenv('ETHERSCAN_API_KEY')

        base_url = f'https://api.etherscan.io/v2/api?chainid={chain_id}'
        tx_url = f"{base_url}&module=proxy&action=eth_getTransactionByHash&txhash={tx_hash}&apikey={etherscan_key}"

        try:
            resp = requests.get(tx_url)
            logger.info(f"[BNB] Etherscan HTTP {resp.status_code}, body = {resp.text}")
            tx_resp = resp.json()
            tx_data = tx_resp.get('result')
            if not tx_data:
                logger.warning(f"[BNB] no `result` in proxy response")
                return False

            to_address = tx_data['to'].lower()
            value_wei = int(tx_data['value'], 16)
            actual_crypto_amount = value_wei / (10 ** 18)  # Convert wei to ETH/BNB
            logger.info(f"[BNB] to_address     = {to_address}")
            logger.info(f"[BNB] expected_addr = {expected_address}")
            logger.info(f"[BNB] raw value_wei = {tx_data['value']} → actual_crypto_amount = {actual_crypto_amount} BNB")
            logger.info(f"[BNB] expected_bnb  = {usd_amount} / {crypto_price} = {expected_crypto_amount}")


            if to_address != expected_address:
                return False

            # Compare with 1% tolerance for price fluctuations
            if actual_crypto_amount < expected_crypto_amount * 0.90:
                logger.warning(f"[BNB] actual_bnb {actual_crypto_amount} is more than 10% below expectation")
                return False
                #passed all checks
            logger.info(f"[BNB] Transaction verified successfully")
            return True

        except Exception as e:
            logger.error(f"[{currency}] Verification error: {e}")
            return False

    elif currency == 'SOL':
        solscan_api_key = os.getenv("SOLSCAN_API_KEY")
        headers = {"accept": "application/json", "token": solscan_api_key}

        try:
            async with aiohttp.ClientSession() as session:
                url = f"https://public-api.solscan.io/transaction/{tx_hash}"
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return False
                    tx_data = await resp.json()

                    for instruction in tx_data.get("parsedInstruction", []):
                        if instruction.get("type") == "transfer":
                            info = instruction.get("info", {})
                            destination = info.get("destination", "").lower()
                            lamports = float(info.get("lamports", 0))
                            actual_sol_amount = lamports / 1e9

                            if destination == expected_address:
                                # Compare with 1% tolerance
                                return abs(actual_sol_amount - expected_crypto_amount) < (expected_crypto_amount * 0.01)
            return False
        except Exception as e:
            logger.error(f"[SOL] Verification error: {e}")
            return False

    return False


def rate_limit(max_calls: int, time_frame: int):
    def decorator(func):
        user_stats = {}
        
        @wraps(func)
        async def wrapped(update, context, *args, **kwargs):
            user_id = update.effective_user.id
            now = datetime.now()
            
            # Initialize user stats if not exists
            if user_id not in user_stats:
                user_stats[user_id] = {
                    'count': 0,
                    'window_start': now
                }
            
            # Reset counter if time window passed
            if now - user_stats[user_id]['window_start'] > timedelta(seconds=time_frame):
                user_stats[user_id] = {
                    'count': 0,
                    'window_start': now
                }
            
            # Check rate limit
            if user_stats[user_id]['count'] >= max_calls:
                await update.message.reply_text(
                    "⏳ Verification limit reached. Please try again after the 6-hour window resets."
                )
                return PAYMENT_CONFIRMATION
            
            user_stats[user_id]['count'] += 1
            return await func(update, context, *args, **kwargs)
        return wrapped
    return decorator

@rate_limit(max_calls=5, time_frame=21600)  # 5 per 6 hours

async def verify_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tx = update.message.text.strip()
    cur = context.user_data['payment_method']
    prod = context.user_data['product']
    amt = prod['price']
    

    
    if not tx.startswith('0x'):
        await update.message.reply_text(
            "❌ *Invalid Transaction Hash*\n\n"
            "Please provide a valid hexadecimal transaction hash. "
            "Check your wallet or use /help for support.",
            parse_mode='Markdown'
        )
        return PAYMENT_CONFIRMATION
    
        # Check if hash exists in records
    if await is_hash_used(tx):
        await update.message.reply_text(
            "❌ *Transaction Already Used*\n\n"
            "This transaction hash has already been used for a previous purchase. "
            "Each purchase requires a unique transaction. "
            "Use /help if you believe this is an error.",
            parse_mode='Markdown'
        )
        return PAYMENT_CONFIRMATION
    
    ok  = await verify_transaction(tx, cur, amt)
    if ok:
        # Log successful transactions to CSV and TXT.
        user = update.effective_user
        log_transaction_csv(user, prod, amt, cur, tx)
        log_hash_txt(tx)
        await send_files(update, context)
        return ConversationHandler.END
    else:
        # Store last attempt time for cooldown
        context.user_data['last_attempt'] = datetime.now()
        
        await update.message.reply_text(
            f"❌ Verification failed. Expected ${amt} worth of {cur}.\n"
            f"Check on {BLOCKCHAIN_EXPLORERS[cur]}{tx}\n\n"
            "Please wait 2 minutes before retrying. Use /help if needed.",
            parse_mode='Markdown'
        )
        return PAYMENT_CONFIRMATION
    


async def cancel_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await update.callback_query.message.reply_text(
        "❌ Payment cancelled. Use /start to begin again."
    )
    return ConversationHandler.END


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not os.path.exists(CSV_FILE):
        await update.message.reply_text("ℹ️ No transactions found in records.")
        return

    with open(CSV_FILE, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        user_transactions = [
            row for row in reader 
            if int(row['user_id']) == user.id
        ]

    if not user_transactions:
        await update.message.reply_text("ℹ️ No completed transactions found for your account.")
        return

    response = ["*Your Transaction History*"]
    for tx in user_transactions:
        response.append(
            f"\n*Product*: {tx['product']}\n"
            f"*Amount*: {tx['price']} {tx['currency']}\n"
            f"*When*: {tx['timestamp']}\n"
            f"*Transaction Hash*: `{tx['tx_hash']}`"
        )

    await update.message.reply_text(
        "\n".join(response),
        parse_mode='Markdown'
    )
    
    

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "*Help & Support*\n\n"
        "For payment or content access issues, please contact support. "
        "We also welcome feedback and suggestions.\n\n"
        "*Contact:*\n"
        "`your_support_email@example.com`",
        parse_mode='Markdown'
    )


async def send_files(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    prod = context.user_data['product']
    chat = update.effective_chat.id
    file_path = os.path.join('files', f"{prod['name']}.pdf")
    with open(file_path, 'rb') as doc:
        await context.bot.send_document(chat_id=chat, document=doc)
    await context.bot.send_message(chat_id=chat, text="✅ Files delivered successfully. Use /help for support.")


async def terms(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(TERMS_MESSAGE, parse_mode='Markdown')

CSV_FILE = 'transactions.csv'
HASHES_FILE = 'hashes.txt'


def log_transaction_csv(user, product, price, currency, tx_hash):
    """Log successful transaction in CSV."""
    is_new = not os.path.exists(CSV_FILE)
    with open(CSV_FILE, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'date', 'username', 'user_id', 'product', 'price', 'currency', 'tx_hash'
        ])
        if is_new:
             writer.writeheader()
        writer.writerow({
            'date': datetime.utcnow().isoformat(),
            'username': user.username if user.username else 'N/A',
            'user_id': user.id,
            'product': product['name'],
            'price': price,
            'currency': currency,
            'tx_hash': tx_hash
        })


def log_hash_txt(tx_hash):
    """Append transaction hash to .txt"""
    with open(HASHES_FILE, mode='a', encoding='utf-8') as f:
        f.write(tx_hash + '\n')

def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    



    conv = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            MAIN_MENU:        [CallbackQueryHandler(handle_category)],
            PRODUCT_SELECTION:[
                CallbackQueryHandler(handle_product,  pattern='^product_'),
                CallbackQueryHandler(start,           pattern='^back_main$'),
            ],
            PAYMENT_METHOD:  [
                CallbackQueryHandler(handle_payment,  pattern='^pay_'),
                CallbackQueryHandler(handle_category, pattern='^back_products$'),
            ],
            PAYMENT_CONFIRMATION:[
                CallbackQueryHandler(confirm_sol,      pattern='^confirm_sol$'),
                CallbackQueryHandler(confirm_eth,      pattern='^confirm_eth$'),
                CallbackQueryHandler(confirm_bnb, pattern='^confirm_bnb$'),
                CallbackQueryHandler(cancel_payment,   pattern='^cancel_payment$'),
                MessageHandler(filters.TEXT & ~filters.COMMAND, verify_payment),
            ],
        },
        fallbacks=[CommandHandler('terms', terms)],
    )
    app.add_handler(conv)
    app.add_handler(CommandHandler('products', start))
    app.add_handler(CommandHandler('status',   status))
    app.add_handler(CommandHandler('help', help_command))
    app.add_handler(CommandHandler('terms',    terms))

    app.run_polling()


if __name__ == '__main__':
    main()
