# Telegram Course Sales Bot

An archived Python project for browsing digital products, submitting cryptocurrency payments, verifying transaction details, and delivering PDF files over Telegram.

## Development history

Development began around April–May 2025, while I was in high school, and was completed before mid-June 2025. The project was deployed and used to facilitate several real digital-product transactions, fulfilling its original purpose before I discontinued the service.

In December 2026, I recovered the original implementation from a local backup, sanitized sensitive information, improved user-facing messages, and documented the project for my portfolio. This repository preserves the historical implementation rather than presenting it as a newly maintained production payment service.

## Deployment History

The original application was deployed to Vercel through GitHub
integration, using Telegram webhooks to receive incoming bot updates.

The recovered implementation in this repository uses polling
rather than the original webhook-based deployment configuration.
The webhook setup script has been retained for historical reference.

The original deployment is no longer active. This repository
is preserved as an archived portfolio project and is not
intended for immediate production deployment.

## Features

- Telegram inline menus and conversation handlers
- SOL, ETH and BNB payment selections
- Binance price lookups and USD-to-crypto amount calculations
- Etherscan and Solscan transaction lookups
- Duplicate transaction-hash checks and per-user rate limiting
- CSV transaction logging and user-specific transaction history
- PDF delivery through the Telegram Bot API

## Project structure

```text
tg_bot.py                  Main bot
set_webhook.py             Historical webhook configuration helper
tg.env.example             Configuration template
requirements.txt           Python dependencies
transactions.example.csv   Header-only transaction record template
hashes.example.txt         Empty hash record template
files/README.txt            Product document instructions
```

Only the example record files are version-controlled. The local runtime files (`transactions.csv` and `hashes.txt`) are ignored by Git so they cannot be accidentally included in ordinary staging after the bot writes to them. The downloadable starter archive includes a header-only CSV and an empty hash file for convenience; they are not separate public copies of transaction data. No actual customer records, credentials or commercial PDFs are distributed.

## Local configuration

For code inspection or controlled testing only. Do not accept real payments using this archived version.

1. Create a Python virtual environment and install the dependencies from `requirements.txt`.
2. Copy `tg.env.example` to `tg.env` and set your own authorized credentials.
3. Configure the placeholder wallet addresses in `tg_bot.py` for the intended test setup.
4. Supply your own authorized PDF documents as described in `files/README.txt`.
5. Use the supplied empty local records or copy the examples to `transactions.csv` and `hashes.txt`. The CSV must contain its header.

The main file uses polling; the webhook helper is preserved as historical deployment tooling and is not part of the polling startup sequence. Dependency versions were not recovered from the original backup.

## API compatibility and current status

The API integrations were developed for the services available in 2025. Although the original bot was used successfully at the time, it has not been tested against live services since its retirement. Third-party endpoints, authentication requirements, response formats, access tiers and dependency versions may have changed or been deprecated.

In particular, the archived Solscan transaction URL differs from its currently documented transaction-detail endpoint. The archived Ethereum/BNB implementation already references Etherscan's V2 API, but that does not establish that its requests, credentials or assumptions still work. All integrations would require a fresh compatibility review before reactivation. No live transactions or API requests were performed for this portfolio edition.

Current reference documentation:
- [Etherscan API](https://docs.etherscan.io/)
- [Solscan transaction detail API](https://pro-api.solscan.io/pro-api-docs/v2.0/ref/v2-transaction-detail)

## Known limitations

The source passes syntax validation but has not been tested against live APIs for this portfolio edition. It contains historical limitations: the hash format check rejects normal Solana signatures, the transaction history reader expects a different date field than the CSV writer, execution success and confirmation are not explicitly checked, and the stored timer/cooldown state is not fully enforced. API compatibility, replay protection, address validation, and transaction finality would need further testing and improvements before any real payment use.

The original functionality is retained for educational and portfolio purposes. No credentials, customer records or commercial content are included.
