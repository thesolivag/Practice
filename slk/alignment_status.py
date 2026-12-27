"""Shared text for alignment worker and lightweight Telegram webhook menus."""

def reading_label(reading):
    text=reading.get('status','pending')
    observed=reading.get('data_as_of')
    if reading.get('fresh') is False:
        text+=' · last known'+(' '+observed if observed else '')+' · waiting for current broker candles'
    elif reading.get('market_closed'):
        text+=' · market closed'+(' · data through '+observed if observed else '')
    return text
