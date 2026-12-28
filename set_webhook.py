import requests

BOT_TOKEN = 'YOUR_TELEGRAM_BOT_TOKEN'
WEBHOOK_URL = 'YOUR_WEBHOOK_URL'

response = requests.post(
    f'https://api.telegram.org/bot{BOT_TOKEN}/setWebhook',
    data={'url': WEBHOOK_URL}
)

print(response.json())
