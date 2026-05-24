import logging
import MetaTrader5 as mt5
from typing import Dict, Any

from .mt5_client import initialize_mt5

logger = logging.getLogger(__name__)

def execute_mt5_order(
    symbol: str,
    action: str,
    lot_size: float,
    stop_loss: float = None,
    take_profit: float = None,
    magic_number: int = 20260518,
    comment: str = "TradingAgents"
) -> Dict[str, Any]:
    """
    Invia un ordine reale a MetaTrader 5 basato sul verdetto del Portfolio Manager.
    
    Args:
        symbol (str): Ticker dello strumento (es. 'XAUUSD'). Se termina con '=X' viene ripulito.
        action (str): L'azione finale ('Buy', 'Overweight', 'Sell', 'Underweight', 'Hold').
        lot_size (float): Dimensione del lotto richiesta (es. 0.01).
        stop_loss (float, optional): Livello dello Stop Loss.
        take_profit (float, optional): Livello del Take Profit.
        magic_number (int): ID unico dell'operazione.
        comment (str): Commento allegato all'ordine.
        
    Returns:
        dict: Stato dell'ordine e messaggi diagnostici.
    """
    report = {
        "success": False,
        "ticket": None,
        "error_code": None,
        "message": ""
    }

    # Hard bounds check on lot size to prevent accidental high-volume trades from ever reaching MT5
    if lot_size < 0.01 or lot_size > 0.10:
        report["message"] = f"Ordine rifiutato: Lotto di dimensione non sicura ({lot_size}). Deve essere compreso tra 0.01 e 0.10."
        logger.error(f"Errore: Tentativo di piazzare un ordine con dimensione lotto non sicura: {lot_size}. Ordine cancellato.")
        return report

    # Pulizia del simbolo
    symbol_upper = symbol.upper()
    if symbol_upper.endswith("=X"):
        symbol_upper = symbol_upper[:-2]
    symbol_upper = symbol_upper.replace("-", "")

    # Verifica dell'azione
    action_upper = action.upper()
    if action_upper in ["HOLD"]:
        report["message"] = "Ordine non inviato: l'azione consigliata è HOLD."
        return report

    # Mappatura ordine Buy/Sell
    if action_upper in ["BUY", "OVERWEIGHT"]:
        order_type = mt5.ORDER_TYPE_BUY
    elif action_upper in ["SELL", "UNDERWEIGHT"]:
        order_type = mt5.ORDER_TYPE_SELL
    else:
        report["message"] = f"Ordine non inviato: azione '{action}' non riconosciuta."
        return report

    # Connessione a MT5
    if not initialize_mt5():
        report["message"] = "Errore di connessione a MT5. Impossibile posizionare l'ordine."
        return report

    # Assicurati che lo strumento sia visibile su MT5
    selected = mt5.symbol_select(symbol_upper, True)
    if not selected:
        report["message"] = f"Errore: Lo strumento {symbol_upper} non è disponibile o non è stato selezionato in MT5."
        return report

    # Recupera i dettagli live dello strumento
    symbol_info = mt5.symbol_info(symbol_upper)
    if symbol_info is None:
        report["message"] = f"Errore: Impossibile recuperare i dettagli dello strumento {symbol_upper}."
        return report

    # Calcolo prezzi correnti
    tick = mt5.symbol_info_tick(symbol_upper)
    if tick is None:
        report["message"] = f"Errore: Impossibile ottenere il tick corrente per lo strumento {symbol_upper}."
        return report

    price = tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid

    # Arrotonda Stop Loss e Take Profit in base ai punti decimali dello strumento
    digits = symbol_info.digits
    price = round(price, digits)
    
    # Enforce strict agent-calculated Stop Loss and Take Profit
    if stop_loss is None or stop_loss <= 0 or take_profit is None or take_profit <= 0:
        report["message"] = "Ordine rifiutato: Stop Loss e/o Take Profit non forniti o non validi."
        logger.error(f"Errore: Gli agenti non hanno calcolato lo Stop Loss o il Take Profit per lo strumento {symbol_upper} (SL: {stop_loss}, TP: {take_profit}). Ordine cancellato.")
        return report

    formatted_sl = round(stop_loss, digits)
    formatted_tp = round(take_profit, digits)

    # Validazione di sicurezza stop limits (errore MT5 10016)
    stoplevel = symbol_info.trade_stops_level * symbol_info.point
    
    # Rilevamento e correzione automatica se l'agente ha scambiato SL e TP o li ha calcolati sul lato errato del prezzo
    if order_type == mt5.ORDER_TYPE_SELL:
        if formatted_sl is not None and formatted_tp is not None:
            if formatted_sl < price and formatted_tp > price:
                logger.warning(f"Rilevato scambio di SL e TP per ordine SELL (SL: {formatted_sl} < {price}, TP: {formatted_tp} > {price}). Eseguo lo swap correttivo.")
                formatted_sl, formatted_tp = formatted_tp, formatted_sl
        
        if formatted_sl is not None and formatted_sl < price:
            logger.warning(f"Stop Loss per ordine SELL è sotto il prezzo corrente ({formatted_sl} < {price}). Lo imposto sopra.")
            offset = max(price * 0.01, stoplevel + (symbol_info.point * 10))
            formatted_sl = round(price + offset, digits)
            
        if formatted_tp is not None and formatted_tp > price:
            logger.warning(f"Take Profit per ordine SELL è sopra il prezzo corrente ({formatted_tp} > {price}). Lo imposto sotto.")
            offset = max(price * 0.015, stoplevel + (symbol_info.point * 10))
            formatted_tp = round(price - offset, digits)

    elif order_type == mt5.ORDER_TYPE_BUY:
        if formatted_sl is not None and formatted_tp is not None:
            if formatted_sl > price and formatted_tp < price:
                logger.warning(f"Rilevato scambio di SL e TP per ordine BUY (SL: {formatted_sl} > {price}, TP: {formatted_tp} < {price}). Eseguo lo swap correttivo.")
                formatted_sl, formatted_tp = formatted_tp, formatted_sl
        
        if formatted_sl is not None and formatted_sl > price:
            logger.warning(f"Stop Loss per ordine BUY è sopra il prezzo corrente ({formatted_sl} > {price}). Lo imposto sotto.")
            offset = max(price * 0.01, stoplevel + (symbol_info.point * 10))
            formatted_sl = round(price - offset, digits)
            
        if formatted_tp is not None and formatted_tp < price:
            logger.warning(f"Take Profit per ordine BUY è sotto il prezzo corrente ({formatted_tp} < {price}). Lo imposto sopra.")
            offset = max(price * 0.015, stoplevel + (symbol_info.point * 10))
            formatted_tp = round(price + offset, digits)

    # Verifica stoplevel minima consentita dal broker
    if formatted_sl is not None:
        price_diff = abs(price - formatted_sl)
        if price_diff < stoplevel:
            logger.warning(f"Stop Loss troppo vicino al prezzo corrente ({price_diff} < {stoplevel}). Correzione automatica in corso.")
            offset = stoplevel + (symbol_info.point * 5)
            if order_type == mt5.ORDER_TYPE_BUY:
                formatted_sl = round(price - offset, digits)
            else:
                formatted_sl = round(price + offset, digits)

    if formatted_tp is not None:
        price_diff = abs(price - formatted_tp)
        if price_diff < stoplevel:
            logger.warning(f"Take Profit troppo vicino al prezzo corrente ({price_diff} < {stoplevel}). Correzione automatica in corso.")
            offset = stoplevel + (symbol_info.point * 5)
            if order_type == mt5.ORDER_TYPE_BUY:
                formatted_tp = round(price + offset, digits)
            else:
                formatted_tp = round(price - offset, digits)

    logger.info(f"Invio ordine MT5 per {symbol_upper} ({action_upper}) - Lotto: {lot_size} | Prezzo: {price} | SL: {formatted_sl} | TP: {formatted_tp}")

    # Costruzione della richiesta
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_upper,
        "volume": float(lot_size),
        "type": order_type,
        "price": float(price),
        "deviation": 20,
        "magic": int(magic_number),
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
    }

    if formatted_sl is not None:
        request["sl"] = float(formatted_sl)
    if formatted_tp is not None:
        request["tp"] = float(formatted_tp)

    # Elenco dei tipi di filling supportati dai broker da provare in cascata
    filling_modes = [
        mt5.ORDER_FILLING_IOC,  # Immediate or Cancel
        mt5.ORDER_FILLING_FOK,  # Fill or Kill
        mt5.ORDER_FILLING_RETURN # Standard Return
    ]

    result = None
    for filling in filling_modes:
        request["type_filling"] = filling
        result = mt5.order_send(request)
        if result is not None and result.retcode == mt5.TRADE_RETCODE_DONE:
            logger.info(f"Ordine eseguito con successo su MT5! Ticket: #{result.order}")
            report["success"] = True
            report["ticket"] = result.order
            report["message"] = f"Ordine eseguito con successo! Ticket #{result.order} | Azione: {action_upper} | Lotti: {lot_size} | Prezzo: {price}"
            return report
        else:
            if result is not None:
                logger.warning(f"Tentativo fallito con tipo di filling {filling}. Codice di ritorno broker: {result.retcode} ({result.comment})")

    # Se tutti i tentativi di filling falliscono, riporta l'ultimo errore
    if result is not None:
        report["error_code"] = result.retcode
        report["message"] = f"Errore nell'invio dell'ordine a MT5: {result.comment} (Codice errore broker: {result.retcode})"
    else:
        last_error = mt5.last_error()
        report["error_code"] = last_error[0]
        report["message"] = f"Errore sconosciuto MT5 durante l'invio dell'ordine. Dettagli: {last_error[1]}"

    return report


def close_mt5_position(
    ticket: int,
    symbol: str,
    volume: float,
    pos_type: int,
    magic_number: int = 20260518,
    comment: str = "Close TradingAgents"
) -> Dict[str, Any]:
    """
    Chiude una posizione aperta su MetaTrader 5 inviando l'ordine opposto.
    
    Args:
        ticket (int): Ticket della posizione da chiudere.
        symbol (str): Ticker dello strumento.
        volume (float): Volume/lotti da chiudere.
        pos_type (int): Tipo della posizione (0 per BUY, 1 per SELL).
        magic_number (int): ID unico dell'operazione.
        comment (str): Commento allegato all'ordine.
        
    Returns:
        dict: Risultato dell'operazione di chiusura.
    """
    report = {
        "success": False,
        "error_code": None,
        "message": ""
    }

    # Connessione a MT5
    if not initialize_mt5():
        report["message"] = "Errore di connessione a MT5. Impossibile chiudere la posizione."
        return report

    # Pulizia del simbolo
    symbol_upper = symbol.upper()
    if symbol_upper.endswith("=X"):
        symbol_upper = symbol_upper[:-2]
    symbol_upper = symbol_upper.replace("-", "")

    # Determina l'azione contraria per chiudere
    if pos_type == 0:  # POSITION_TYPE_BUY -> vende per chiudere
        order_type = mt5.ORDER_TYPE_SELL
    elif pos_type == 1:  # POSITION_TYPE_SELL -> compra per chiudere
        order_type = mt5.ORDER_TYPE_BUY
    else:
        report["message"] = f"Tipo di posizione non supportato: {pos_type}"
        logger.error(f"Errore: Tipo di posizione non valido per la chiusura: {pos_type}")
        return report

    # Assicurati che lo strumento sia visibile
    mt5.symbol_select(symbol_upper, True)

    # Recupera i dettagli live dello strumento
    symbol_info = mt5.symbol_info(symbol_upper)
    if symbol_info is None:
        report["message"] = f"Errore: Impossibile recuperare i dettagli dello strumento {symbol_upper}."
        return report

    # Calcolo prezzi correnti per la chiusura
    tick = mt5.symbol_info_tick(symbol_upper)
    if tick is None:
        report["message"] = f"Errore: Impossibile ottenere il tick corrente per lo strumento {symbol_upper}."
        return report

    # Se vendiamo (chiusura BUY) usiamo Bid, se compriamo (chiusura SELL) usiamo Ask
    price = tick.bid if order_type == mt5.ORDER_TYPE_SELL else tick.ask
    digits = symbol_info.digits
    price = round(price, digits)

    logger.info(f"Invio richiesta chiusura posizione #{ticket} per {symbol_upper} - Lotto: {volume} | Prezzo: {price}")

    # Costruzione della richiesta di chiusura
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_upper,
        "volume": float(volume),
        "type": order_type,
        "position": int(ticket),
        "price": float(price),
        "deviation": 20,
        "magic": int(magic_number),
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
    }

    filling_modes = [
        mt5.ORDER_FILLING_IOC,
        mt5.ORDER_FILLING_FOK,
        mt5.ORDER_FILLING_RETURN
    ]

    result = None
    for filling in filling_modes:
        request["type_filling"] = filling
        result = mt5.order_send(request)
        if result is not None and result.retcode == mt5.TRADE_RETCODE_DONE:
            logger.info(f"Posizione #{ticket} chiusa con successo su MT5! Prezzo: {price}")
            report["success"] = True
            report["message"] = f"Posizione #{ticket} chiusa con successo! Prezzo: {price}"
            return report
        else:
            if result is not None:
                logger.warning(f"Chiusura fallita con filling {filling}. Codice di ritorno: {result.retcode} ({result.comment})")

    # Se tutti i tentativi falliscono
    if result is not None:
        report["error_code"] = result.retcode
        report["message"] = f"Errore nella chiusura della posizione su MT5: {result.comment} (Codice broker: {result.retcode})"
    else:
        last_error = mt5.last_error()
        report["error_code"] = last_error[0]
        report["message"] = f"Errore sconosciuto MT5 durante la chiusura. Dettagli: {last_error[1]}"

    return report

