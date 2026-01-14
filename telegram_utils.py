import requests
import logging
import config

logger = logging.getLogger(__name__)

def send_telegram_message(message: str, reply_markup: dict = None):
    """
    Sends a message to the configured Telegram chat/topic.
    """
    if not config.TELEGRAM_BOT_TOKEN or config.TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.warning("Telegram Bot Token not set. Skipping notification.")
        return

    if not config.TELEGRAM_CHAT_ID:
        logger.warning("Telegram Chat ID not set. Skipping notification.")
        return

    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }

    if reply_markup:
        payload['reply_markup'] = reply_markup

    # Add message_thread_id if defined (for topics)
    if hasattr(config, 'TELEGRAM_TOPIC_ID') and config.TELEGRAM_TOPIC_ID:
        payload['message_thread_id'] = config.TELEGRAM_TOPIC_ID

    response = None
    try:
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        logger.info("Telegram notification sent successfully.")
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")
        if response is not None:
             logger.error(f"Response: {response.text}")
