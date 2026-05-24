import logging
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import MetaTrader5 as mt5
from stockstats import wrap
from typing import Annotated

from .mt5_client import initialize_mt5

logger = logging.getLogger(__name__)

# Mappatura dei timeframe testuali a costanti di MT5
TIMEFRAME_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
    "W1": mt5.TIMEFRAME_W1,
    "MN1": mt5.TIMEFRAME_MN1
}

def get_mt5_ohlcv_dataframe(symbol: str, curr_date: str, count: int = 1000, timeframe_str: str = "D1") -> pd.DataFrame:
    """
    Recupera candele storiche da MT5, le pulisce e restituisce un DataFrame pandas.
    Garantisce la rimozione del look-ahead bias filtrando le candele successive a curr_date.
    """
    if not initialize_mt5():
        raise RuntimeError("Impossibile connettersi a MetaTrader 5.")

    symbol_upper = symbol.upper()
    # Rimuove l'eventuale suffisso '=X' di Yahoo Finance se presente (es. XAUUSD=X -> XAUUSD)
    if symbol_upper.endswith("=X"):
        symbol_upper = symbol_upper[:-2]
    symbol_upper = symbol_upper.replace("-", "")

    # Risoluzione del timeframe
    tf = TIMEFRAME_MAP.get(timeframe_str.upper(), mt5.TIMEFRAME_D1)

    # Conversione della data corrente
    curr_date_dt = pd.to_datetime(curr_date)
    # MT5 richiede la data finale come timezone UTC o locale a seconda del broker,
    # usiamo la data passata convertita in datetime
    curr_datetime = datetime.combine(curr_date_dt.date(), datetime.max.time())

    logger.info(f"Richiesta di {count} candele per {symbol_upper} ({timeframe_str}) fino a {curr_datetime}")

    # Recupero delle candele da MT5
    rates = mt5.copy_rates_from(symbol_upper, tf, curr_datetime, count)
    if rates is None or len(rates) == 0:
        # Tentativo con il ticker originale (con '=X' o come digitato)
        rates = mt5.copy_rates_from(symbol, tf, curr_datetime, count)
        if rates is None or len(rates) == 0:
            raise ValueError(f"Nessun dato trovato su MT5 per il simbolo '{symbol_upper}'")

    # Conversione in DataFrame
    df = pd.DataFrame(rates)
    # Conversione del tempo in datetime standard
    df['time'] = pd.to_datetime(df['time'], unit='s')
    
    # Rinominiamo le colonne per corrispondere allo standard atteso da stockstats
    df = df.rename(columns={
        "time": "Date",
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "tick_volume": "Volume"
    })

    # Pulizia e ordinamento
    df = df.sort_values("Date").reset_index(drop=True)
    df["Date"] = pd.to_datetime(df["Date"])
    
    # Filtro rigoroso anti-look-ahead
    df = df[df["Date"] <= curr_date_dt]
    
    # Normalizzazione tipi di dato per stockstats
    price_cols = ["Open", "High", "Low", "Close", "Volume"]
    for col in price_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        
    df = df.dropna(subset=["Close"])
    return df

def get_mt5_market_data(symbol: str, start_date: str, end_date: str) -> str:
    """
    Modulo compatibile con get_YFin_data_online per caricare i dati OHLCV in formato CSV da MT5.
    """
    try:
        # Sanificazione robusta delle date: se il LLM passa date vuote, nulle o malformate,
        # usiamo fallback sensati invece di generare NaT e far crashare MT5 con count=nan
        today = datetime.now()

        try:
            end_dt = pd.to_datetime(end_date)
            if pd.isna(end_dt):
                raise ValueError("NaT")
        except Exception:
            logger.warning(f"[MT5] end_date non valida ('{end_date}'), utilizzo data odierna come fallback.")
            end_dt = today

        try:
            start_dt = pd.to_datetime(start_date)
            if pd.isna(start_dt):
                raise ValueError("NaT")
        except Exception:
            logger.warning(f"[MT5] start_date non valida ('{start_date}'), utilizzo 90 giorni fa come fallback.")
            start_dt = end_dt - timedelta(days=90)

        # Calcola il numero di candele giornaliere necessarie (intero, mai nan)
        days_diff = max(30, int((end_dt - start_dt).days) + 30)

        # Recupera il dataframe
        df = get_mt5_ohlcv_dataframe(symbol, end_dt.strftime("%Y-%m-%d"), count=days_diff, timeframe_str="D1")

        # Filtra per la data d'inizio corretta
        df = df[df["Date"] >= start_dt]

        if df.empty:
            return f"Nessun dato trovato su MT5 per il simbolo '{symbol}' tra {start_date} e {end_date}."

        # Riconverte la data in stringa semplice YYYY-MM-DD
        df_csv = df.copy()
        df_csv["Date"] = df_csv["Date"].dt.strftime("%Y-%m-%d")

        # Genera il file CSV string
        csv_string = df_csv[["Date", "Open", "High", "Low", "Close", "Volume"]].to_csv(index=False)

        header = f"# Dati di mercato MT5 per {symbol.upper()} da {start_date} a {end_date}\n"
        header += f"# Record totali: {len(df_csv)}\n"
        header += f"# Generato il: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

        return header + csv_string
    except Exception as e:
        logger.error(f"Errore nel recupero dati mercato MT5 per {symbol}: {e}")
        return f"Errore nel recupero dati mercato MT5 per {symbol}: {str(e)}"

def get_mt5_technical_indicators(symbol: str, indicator: str, curr_date: str, look_back_days: int) -> str:
    """
    Calcola gli indicatori tecnici su dati reali MT5 e restituisce lo storico in formato testuale.
    """
    # Mappatura degli alias comuni degli indicatori a quelli attesi da stockstats / yfinance
    indicator_clean = indicator.lower().strip()
    alias_map = {
        "macd_signal": "macds",
        "macdsignal": "macds",
        "macd_hist": "macdh",
        "macd_histogram": "macdh",
        "macdhistorian": "macdh",
        "boll_lower": "boll_lb",
        "boll_lb": "boll_lb",
        "boll_upper": "boll_ub",
        "boll_ub": "boll_ub",
    }
    
    if indicator_clean in alias_map:
        indicator_clean = alias_map[indicator_clean]
        
    supported_indicators = [
        "close_50_sma", "close_200_sma", "close_10_ema",
        "macd", "macds", "macdh", "rsi", "boll", "boll_ub", "boll_lb", "atr", "vwma", "mfi"
    ]
    
    if indicator_clean not in supported_indicators:
        return f"Indicator '{indicator}' is not supported. Please choose from: {supported_indicators}"

    try:
        # Recupera le candele storiche (prendiamo un numero sufficiente per calcolare indicatori a lungo termine come SMA 200)
        # 400 candele sono ideali per avere SMA 200 stabili
        df = get_mt5_ohlcv_dataframe(symbol, curr_date, count=400, timeframe_str="D1")
        
        # Calcolo dell'indicatore tramite stockstats
        df_indicators = wrap(df)
        df_indicators["Date"] = df_indicators["Date"].dt.strftime("%Y-%m-%d")
        
        # Forza stockstats a calcolare l'indicatore (es. rsi, macd)
        df_indicators[indicator_clean]
        
        # Definiamo la finestra temporale di look-back
        curr_date_dt = pd.to_datetime(curr_date)
        start_date_dt = curr_date_dt - timedelta(days=look_back_days)
        
        # Filtriamo le righe nella finestra d'interesse
        df_filtered = df_indicators[(df_indicators["Date"] >= start_date_dt.strftime("%Y-%m-%d")) & 
                                    (df_indicators["Date"] <= curr_date_dt.strftime("%Y-%m-%d"))]
        
        df_filtered = df_filtered.sort_values("Date", ascending=False)
        
        ind_string = ""
        for _, row in df_filtered.iterrows():
            val = row[indicator_clean]
            val_str = f"{val:.2f}" if isinstance(val, (int, float)) and not pd.isna(val) else str(val)
            ind_string += f"{row['Date']}: {val_str}\n"
            
        header = f"## Valori di {indicator_clean} (MT5) dal {start_date_dt.strftime('%Y-%m-%d')} al {curr_date}:\n\n"
        return header + ind_string
        
    except Exception as e:
        logger.error(f"Errore nel calcolo degli indicatori MT5 per {symbol}: {e}")
        return f"Errore nel calcolo degli indicatori MT5 per {symbol}: {str(e)}"

def get_mt5_candlestick_breakdown(symbol: str, timeframe: str = "H1", curr_date: str = None) -> str:
    """
    Analisi granulare della price action basata su dati MT5 reali.
    Identifica massimi/minimi recenti, pattern candele e spread live.
    """
    try:
        if not curr_date:
            curr_date = datetime.now().strftime("%Y-%m-%d")
            
        # Recupera le ultime 50 candele del timeframe richiesto
        df = get_mt5_ohlcv_dataframe(symbol, curr_date, count=50, timeframe_str=timeframe)
        
        if df.empty or len(df) < 10:
            return "Dati insufficienti per il breakdown delle candele."

        symbol_upper = symbol.upper()
        if symbol_upper.endswith("=X"):
            symbol_upper = symbol_upper[:-2]
        symbol_upper = symbol_upper.replace("-", "")

        # Recupera lo spread live e i dettagli correnti dello strumento
        symbol_info = mt5.symbol_info(symbol_upper)
        spread_info = ""
        if symbol_info is not None:
            spread_info = f"Prezzo Ask: {symbol_info.ask} | Prezzo Bid: {symbol_info.bid} | Spread Live: {symbol_info.spread} punti (Tick Size: {symbol_info.trade_tick_size})\n"
        
        # Ultima candela chiusa (riga -2 perché la -1 è la candela corrente in corso d'opera)
        last_candle = df.iloc[-2]
        prev_candle = df.iloc[-3]
        
        # Calcolo dei parametri delle candele
        body_size = abs(last_candle["Close"] - last_candle["Open"])
        candle_range = last_candle["High"] - last_candle["Low"]
        body_ratio = (body_size / candle_range) if candle_range > 0 else 0
        
        upper_shadow = last_candle["High"] - max(last_candle["Close"], last_candle["Open"])
        lower_shadow = min(last_candle["Close"], last_candle["Open"]) - last_candle["Low"]
        
        # Identificazione Supporti e Resistenze locali (Massimi e Minimi sulle ultime 20 candele)
        recent_candles = df.tail(20)
        local_resistance = recent_candles["High"].max()
        local_support = recent_candles["Low"].min()
        
        # Rilevamento dei pattern principali
        patterns = []
        is_bullish = last_candle["Close"] > last_candle["Open"]
        
        # 1. Rilevamento Doji
        if candle_range > 0 and body_size / candle_range < 0.1:
            patterns.append("Doji (Indecisione di mercato)")
            
        # 2. Rilevamento Pinbar / Hammer
        if candle_range > 0:
            if lower_shadow / candle_range > 0.6 and body_ratio < 0.3:
                patterns.append("Pinbar Rialzista / Hammer (Segnale di potenziale inversione LONG)")
            elif upper_shadow / candle_range > 0.6 and body_ratio < 0.3:
                patterns.append("Pinbar Ribassista / Shooting Star (Segnale di potenziale inversione SHORT)")
                
        # 3. Rilevamento Engulfing
        prev_body = abs(prev_candle["Close"] - prev_candle["Open"])
        if body_size > prev_body:
            if is_bullish and prev_candle["Close"] < prev_candle["Open"] and last_candle["Close"] > prev_candle["Open"]:
                patterns.append("Bullish Engulfing (Forte spinta Rialzista)")
            elif not is_bullish and prev_candle["Close"] > prev_candle["Open"] and last_candle["Close"] < prev_candle["Open"]:
                patterns.append("Bearish Engulfing (Forte spinta Ribassista)")

        # Compilazione del report
        report = f"# REPORT BREAKDOWN PRICE ACTION E CANDELE DA MT5 ({symbol.upper()})\n"
        report += f"Timeframe: {timeframe} | Data Analisi: {curr_date}\n"
        report += spread_info
        report += "\n## 📊 Livelli Chiave Recenti (Ultime 20 Candele):\n"
        report += f"- Resistenza Locale: {local_resistance:.2f}\n"
        report += f"- Supporto Locale: {local_support:.2f}\n"
        report += f"- Ultimo Prezzo di Chiusura: {last_candle['Close']:.2f}\n"
        
        report += "\n## 🕯️ Dettagli Price Action Ultima Candela Chiusa:\n"
        report += f"- Apertura: {last_candle['Open']:.2f} | Massimo: {last_candle['High']:.2f} | Minimo: {last_candle['Low']:.2f} | Chiusura: {last_candle['Close']:.2f}\n"
        report += f"- Range Totale: {candle_range:.2f} punti\n"
        report += f"- Rapporto Corpo/Range (Body Ratio): {body_ratio:.2%}\n"
        report += f"- Ombra Superiore: {upper_shadow:.2f} punti | Ombra Inferiore: {lower_shadow:.2f} punti\n"
        
        report += "\n## 🚨 Pattern di Candele Rilevati:\n"
        if patterns:
            for p in patterns:
                report += f"- **{p}**\n"
        else:
            report += "- Nessun pattern classico evidente rilevato sull'ultima candela.\n"
            
        return report
    except Exception as e:
        logger.error(f"Errore nel breakdown delle candele MT5 per {symbol}: {e}")
        return f"Errore nel breakdown delle candele MT5 per {symbol}: {str(e)}"

def get_mt5_account_info() -> str:
    """
    Interroga MT5 per recuperare le informazioni finanziarie in tempo reale sul conto di trading.
    Utilizzato dal Risk Manager per il dimensionamento ottimale della posizione.
    """
    try:
        if not initialize_mt5():
            return "Errore: Impossibile connettersi a MT5 per recuperare i dettagli dell'account."

        account_info = mt5.account_info()
        if account_info is None:
            return f"Errore: Impossibile ottenere i dettagli dell'account da MT5. Codice errore: {mt5.last_error()}"

        report = "# INFORMAZIONI CONTO REAL-TIME METATRADER 5\n"
        report += f"- ID Account: #{account_info.login}\n"
        report += f"- Intestatario: {account_info.name}\n"
        report += f"- Server: {account_info.server}\n"
        report += f"- Broker: {account_info.company}\n"
        report += f"- Valuta: {account_info.currency}\n"
        report += f"- Leva: 1:{account_info.leverage}\n"
        report += f"- Saldo (Balance): {account_info.balance:.2f} {account_info.currency}\n"
        report += f"- Contovalore (Equity): {account_info.equity:.2f} {account_info.currency}\n"
        report += f"- Margine Utilizzato: {account_info.margin:.2f} {account_info.currency}\n"
        report += f"- Margine Libero (Free Margin): {account_info.margin_free:.2f} {account_info.currency}\n"
        report += f"- Livello di Margine (Margin Level): {account_info.margin_level:.2f}%\n"
        
        return report
    except Exception as e:
        logger.error(f"Errore nel recupero dei dettagli dell'account MT5: {e}")
        return f"Errore nel recupero dei dettagli dell'account MT5: {str(e)}"

def get_mt5_open_positions(symbol: str) -> str:
    """
    Rileva le posizioni attualmente aperte a mercato su MT5 per lo strumento richiesto.
    Utilizzato dal Risk Manager e dal Trader per valutare l'esposizione corrente.
    """
    try:
        if not initialize_mt5():
            return "Errore: Impossibile connettersi a MT5 per recuperare le posizioni aperte."

        symbol_upper = symbol.upper()
        if symbol_upper.endswith("=X"):
            symbol_upper = symbol_upper[:-2]
        symbol_upper = symbol_upper.replace("-", "")

        # Recupera le posizioni aperte filtrando per il simbolo
        positions = mt5.positions_get(symbol=symbol_upper)
        
        if positions is None:
            return f"Errore durante il recupero delle posizioni. Codice errore: {mt5.last_error()}"
            
        if len(positions) == 0:
            return f"Nessuna posizione aperta a mercato su MT5 per lo strumento '{symbol_upper}'."

        report = f"# POSIZIONI ATTUALMENTE APERTE SU MT5 PER {symbol_upper}\n"
        report += f"Posizioni totali attive: {len(positions)}\n\n"
        
        for pos in positions:
            # pos.type: 0 per BUY, 1 per SELL
            pos_type_str = "BUY" if pos.type == 0 else "SELL"
            
            report += f"### Ticket #{pos.ticket}\n"
            report += f"- Tipo Operazione: **{pos_type_str}**\n"
            report += f"- Lotti a mercato: {pos.volume}\n"
            report += f"- Prezzo di Ingresso: {pos.price_open:.2f}\n"
            report += f"- Prezzo Corrente: {pos.price_current:.2f}\n"
            report += f"- Stop Loss (SL) Impostato: {pos.sl if pos.sl > 0 else 'Nessuno'}\n"
            report += f"- Take Profit (TP) Impostato: {pos.tp if pos.tp > 0 else 'Nessuno'}\n"
            report += f"- Swap Accumulato: {pos.swap:.2f}\n"
            report += f"- Profitto/Perdita Corrente: **{pos.profit:.2f}** (nella valuta del conto)\n"
            report += "-----------------------------------------\n"
            
        return report
    except Exception as e:
        logger.error(f"Errore nel recupero delle posizioni aperte su MT5 per {symbol}: {e}")
        return f"Errore nel recupero delle posizioni aperte su MT5 per {symbol}: {str(e)}"

