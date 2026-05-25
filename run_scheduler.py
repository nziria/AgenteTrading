import os
import sys

# Configura gli stream di standard output e error per supportare UTF-8 ed evitare crash di codifica su Windows
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

import time
import logging
import datetime
from pathlib import Path
from dotenv import load_dotenv

# Carica il file .env prima di importare il framework
load_dotenv()

# Configura il logger del pianificatore
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("scheduler.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("Scheduler")

# Importa i moduli necessari del framework
try:
    from tradingagents.graph.trading_graph import TradingAgentsGraph
    from tradingagents.default_config import DEFAULT_CONFIG
    from cli.main import save_report_to_disk
except ImportError as e:
    logger.error(f"Errore durante l'importazione del framework TradingAgents: {e}")
    logger.error("Assicurati di avviare lo script tramite: uv run python run_scheduler.py")
    sys.exit(1)

def run_single_cycle(ticker: str = None):
    """Esegue un singolo ciclo completo di analisi e trading automatico."""
    if ticker is None:
        ticker = os.getenv("TRADINGAGENTS_TICKER", "XAUUSD=X")
    today_str = datetime.datetime.now().strftime("%Y-%m-%d")
    timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    
    logger.info("=" * 80)
    logger.info(f"AVVIO ANALISI AUTOMATIZZATA PER {ticker} - DATA: {today_str}")
    logger.info("=" * 80)

    # Forza le configurazioni richieste nel DEFAULT_CONFIG
    config = DEFAULT_CONFIG.copy()
    
    # Assicura l'utilizzo dei modelli Qwen locali configurati
    config["quick_think_llm"] = os.getenv("TRADINGAGENTS_QUICK_THINK_LLM", "qwen2.5:3b")
    config["deep_think_llm"] = os.getenv("TRADINGAGENTS_DEEP_THINK_LLM", "qwen2.5:7b")
    config["llm_provider"] = "ollama"
    config["output_language"] = "Italian"
    
    # Visualizza i dettagli della configurazione attiva per trasparenza
    logger.info(f"Modelli LLM attivi: Quick={config['quick_think_llm']} | Deep={config['deep_think_llm']}")
    logger.info(f"Fornitori dati: Stock={config['data_vendors'].get('core_stock_apis')} | Indicatori={config['data_vendors'].get('technical_indicators')}")
    logger.info(f"Auto-Trading MT5 abilitato: {os.getenv('MT5_AUTO_TRADE_ENABLED', 'false').upper()}")

    # Inizializza il grafo di TradingAgents
    try:
        ta = TradingAgentsGraph(debug=True, config=config)
    except Exception as e:
        logger.error(f"Errore durante l'inizializzazione del grafo: {e}")
        return False

    # Avvia la propagazione nel grafo multi-agente (esegue l'analisi e l'eventuale ordine reale su MT5)
    try:
        final_state, decision = ta.propagate(ticker, today_str)
        logger.info(f"Verdetto finale degli agenti per {ticker}: {decision}")
    except Exception as e:
        logger.error(f"Errore durante l'esecuzione del grafo: {e}")
        return False

    # Salvataggio automatico del report completo nel percorso di default (reports/)
    try:
        save_path = Path.cwd() / "reports" / f"{ticker}_{timestamp_str}"
        report_file = save_report_to_disk(final_state, ticker, save_path)
        logger.info(f"[SUCCESS] Report completo salvato con successo in: {save_path.resolve()}")
        logger.info(f"  File report principale: {report_file.name}")
    except Exception as e:
        logger.error(f"Errore durante il salvataggio automatico del report: {e}")

    # Verifica se è presente un risultato di esecuzione ordine MT5 reale e stampalo
    mt5_result = final_state.get("mt5_execution_result")
    if mt5_result:
        logger.info(f"[MT5 TRANSACTION] Risultato: Successo={mt5_result.get('success')} | Messaggio: {mt5_result.get('message')}")

    logger.info("=" * 80)
    logger.info("CICLO DI ANALISI COMPLETATO CON SUCCESSO!")
    logger.info("=" * 80)
    return True

def audit_and_manage_positions(ticker: str) -> dict:
    """
    Controlla le posizioni aperte su MT5 per il ticker fornito.
    - Chiude le posizioni che hanno superato la soglia di profitto fluttuante impostata in .env.
    - Per Forex (EURUSD e GBPUSD), implementa TP scalato e Trailing Stop persistente.
    - Restituisce il conteggio aggiornato delle posizioni attive e se il cap è stato raggiunto.
    """
    import json
    import MetaTrader5 as mt5
    from tradingagents.dataflows.mt5_client import initialize_mt5
    from tradingagents.dataflows.mt5_executor import close_mt5_position

    # Carica le soglie e i limiti da .env
    default_profit_threshold = float(os.getenv("MT5_PROFIT_TAKING_THRESHOLD", "5.00"))

    symbol_clean = ticker.upper().replace("-", "").replace("=X", "")
    is_forex = symbol_clean in ["EURUSD", "GBPUSD"]

    # Limite massimo di posizioni: 3 per BTC-USD, altrimenti 2 (o configurato in .env)
    if symbol_clean == "BTCUSD":
        max_positions = 3
    else:
        max_positions = int(os.getenv("MT5_MAX_OPEN_POSITIONS", "2"))

    if not initialize_mt5():
        logger.error("[AUDIT] Impossibile connettersi a MetaTrader 5 per l'audit delle posizioni.")
        return {"open_positions_count": 0, "has_reached_cap": False}

    # Pulizia simbolo per MT5
    symbol_upper = ticker.upper()
    if symbol_upper.endswith("=X"):
        symbol_upper = symbol_upper[:-2]
    symbol_upper = symbol_upper.replace("-", "")

    # Recupera le posizioni aperte per questo simbolo
    positions = mt5.positions_get(symbol=symbol_upper)
    
    if positions is None:
        logger.error(f"[AUDIT] Errore nel recupero delle posizioni aperte per {symbol_upper} (Codice errore: {mt5.last_error()})")
        return {"open_positions_count": 0, "has_reached_cap": False}

    logger.info(f"[AUDIT] Trovate {len(positions)} posizioni totali aperte per {symbol_upper}")

    # Gestione del Trailing Stop persistente per Forex
    trailing_state = {}
    trailing_file = Path.home() / ".tradingagents" / "memory" / "trailing_profits.json"
    if is_forex:
        trailing_file.parent.mkdir(parents=True, exist_ok=True)
        if trailing_file.exists():
            try:
                trailing_state = json.loads(trailing_file.read_text(encoding="utf-8"))
            except Exception as e:
                logger.error(f"[AUDIT] Errore nel caricamento del file trailing: {e}")

        # Garbage collection: tieni solo i ticket attualmente attivi per questo simbolo
        active_tickets = {str(pos.ticket) for pos in positions}
        trailing_state = {k: v for k, v in trailing_state.items() if k in active_tickets}

    active_count = 0
    for pos in positions:
        ticket = pos.ticket
        volume = pos.volume
        profit = pos.profit
        pos_type = pos.type
        pos_type_str = "BUY" if pos_type == 0 else "SELL"

        if is_forex:
            # Calcolo dei parametri dinamici in base al volume/lotto
            volume_factor = volume / 0.01
            tp_threshold = volume_factor * 1.50
            trailing_start = volume_factor * 0.50
            trailing_pullback = volume_factor * 0.25

            logger.info(f"[FOREX AUDIT] Posizione #{ticket} ({pos_type_str}) - Volume: {volume} lotti | Profitto: {profit:.2f} USD")
            logger.info(f"  -> TP Soglia: {tp_threshold:.2f} USD | Trailing Start: {trailing_start:.2f} USD | Pullback: {trailing_pullback:.2f} USD")

            # Recupera o inizializza lo stato per questa posizione
            ticket_str = str(ticket)
            if ticket_str not in trailing_state:
                trailing_state[ticket_str] = {
                    "max_profit": 0.0,
                    "trailing_activated": False
                }

            state_entry = trailing_state[ticket_str]

            # Aggiorna il massimo profitto osservato
            if profit > state_entry["max_profit"]:
                state_entry["max_profit"] = profit
                logger.info(f"  -> Nuovo Massimo Profitto registrato per #{ticket}: {profit:.2f} USD")

            # Controlla se attivare il trailing stop
            if not state_entry["trailing_activated"] and profit >= trailing_start:
                state_entry["trailing_activated"] = True
                logger.info(f"  -> [TRAILING ACTIVATED] Il profitto ha raggiunto {profit:.2f} USD. Trailing stop attivo per #{ticket}!")

            # Verifica le condizioni di chiusura
            close_position = False
            close_reason = ""

            if profit >= tp_threshold:
                close_position = True
                close_reason = f"TP scalato raggiunto ({profit:.2f} USD >= {tp_threshold:.2f} USD)"
            elif state_entry["trailing_activated"]:
                stop_limit = state_entry["max_profit"] - trailing_pullback
                if profit < stop_limit:
                    close_position = True
                    close_reason = f"Trailing stop scattato (profitto {profit:.2f} USD < limite {stop_limit:.2f} USD, massimo {state_entry['max_profit']:.2f} USD)"

            if close_position:
                logger.info(f"[FOREX-CLOSE] Chiudo la posizione #{ticket} per {ticker}. Motivo: {close_reason}")
                close_res = close_mt5_position(ticket=ticket, symbol=symbol_upper, volume=volume, pos_type=pos_type)
                if close_res.get("success"):
                    logger.info(f"[SUCCESS] Posizione #{ticket} chiusa con successo!")
                    if ticket_str in trailing_state:
                        del trailing_state[ticket_str]
                else:
                    logger.error(f"[ERROR] Chiusura posizione #{ticket} fallita: {close_res.get('message')}")
                    active_count += 1
            else:
                if state_entry["trailing_activated"]:
                    stop_limit = state_entry["max_profit"] - trailing_pullback
                    logger.info(f"  -> Mantenuta aperta. Trailing attivo. Limite di uscita: {stop_limit:.2f} USD")
                else:
                    logger.info(f"  -> Mantenuta aperta. In attesa di TP o Trailing Start.")
                active_count += 1

        else:
            # Audit standard per gli altri asset
            logger.info(f"[AUDIT] Posizione #{ticket} ({pos_type_str}) - Volume: {volume} lotti | Profitto: {profit:.2f} USD")
            if profit >= default_profit_threshold:
                logger.info(f"[PROFIT-TAKING] Il profitto fluttuante ({profit:.2f} USD) supera la soglia di {default_profit_threshold:.2f} USD. Chiusura...")
                close_res = close_mt5_position(ticket=ticket, symbol=symbol_upper, volume=volume, pos_type=pos_type)
                if close_res.get("success"):
                    logger.info(f"[SUCCESS] Posizione #{ticket} chiusa con successo!")
                else:
                    logger.error(f"[ERROR] Chiusura posizione #{ticket} fallita: {close_res.get('message')}")
                    active_count += 1
            else:
                logger.info(f"[AUDIT] Posizione #{ticket} mantenuta aperta (profitto {profit:.2f} USD < soglia {default_profit_threshold:.2f} USD)")
                active_count += 1

    # Salva lo stato dei trailing stop aggiornato per Forex
    if is_forex:
        try:
            trailing_file.write_text(json.dumps(trailing_state, indent=4), encoding="utf-8")
        except Exception as e:
            logger.error(f"[AUDIT] Errore nel salvataggio del file trailing: {e}")

    has_reached_cap = active_count >= max_positions
    return {
        "open_positions_count": active_count,
        "has_reached_cap": has_reached_cap
    }


def main():
    # Caricamento tickers da env o default
    tickers_env = os.getenv("TRADINGAGENTS_TICKERS")
    if tickers_env:
        tickers = [t.strip() for t in tickers_env.split(",") if t.strip()]
    else:
        tickers = ["BTC-USD", "XAUUSD", "EURUSD", "GBPUSD"]

    # Se viene passato un argomento CLI, sovrascrivi la lista per far girare solo quel ticker
    if len(sys.argv) > 1:
        tickers = [sys.argv[1]]

    interval_minutes = 10
    interval_seconds = interval_minutes * 60

    print("┌────────────────────────────────────────────────────────┐")
    print("│         TRADINGAGENTS - SCHEDULER AUTOMATICO           │")
    print("│                                                        │")
    print(f"│  • Frequenza di esecuzione: Ogni {interval_minutes} minuti           │")
    print(f"│  • Ticker a rotazione: {', '.join(tickers):<31} │")
    print("│  • Soglia Profit-Taking: $5.00 USD (Forex: $3.00 USD)  │")
    print("│  • Limite Posizioni per Asset: 2                       │")
    print("│  • Lingua output: Italiano                             │")
    print("│  • Modelli: Qwen2.5:3b (Quick) & Qwen2.5:7b (Deep)     │")
    print("│  • Salvataggio report: Automatico (reports/)           │")
    print("└────────────────────────────────────────────────────────┘")

    cycle_index = 0
    # Avvio ciclo infinito
    while True:
        start_time = time.time()
        
        # 1. Determina i ticker attivi per questo ciclo (con restrizione weekend)
        now = datetime.datetime.now()
        is_weekend = (now.weekday() == 4 and now.hour >= 20) or now.weekday() in [5, 6]
        
        if is_weekend:
            logger.info("[RESTRIZIONE WEEKEND] Mercati tradizionali chiusi. Operatività limitata solo a BTC-USD.")
            active_tickers = ["BTC-USD"]
        else:
            active_tickers = tickers
            
        logger.info("=" * 80)
        logger.info(f"AVVIO CICLO #{cycle_index + 1} - CONTROLLO ESPOSIZIONE...")
        logger.info("=" * 80)

        # 2. Esegui audit e raccogli lo stato di esposizione per ogni ticker attivo
        free_tickers = []
        for t in active_tickers:
            audit_res = audit_and_manage_positions(t)
            if not audit_res["has_reached_cap"]:
                free_tickers.append((t, audit_res))
            else:
                logger.warning(f"[EXPOSURE] Ticker {t} ha raggiunto il cap di esposizione massima ({audit_res['open_positions_count']} posizioni).")

        # 3. Seleziona il prossimo ticker libero seguendo l'ordine di rotazione
        selected_ticker = None
        selected_audit = None
        
        for i in range(len(tickers)):
            idx = (cycle_index + i) % len(tickers)
            candidate = tickers[idx]
            # Cerca se il candidato è tra quelli liberi ed attivi
            for t, audit_res in free_tickers:
                if t == candidate:
                    selected_ticker = t
                    selected_audit = audit_res
                    cycle_index = (idx + 1) % len(tickers)
                    break
            if selected_ticker:
                break

        # 4. Esegui la propagazione del grafo sul ticker selezionato, o segnala che tutto è pieno
        if selected_ticker:
            logger.info("=" * 80)
            logger.info(f"SELEZIONATO PER ANALISI: {selected_ticker} (Posizioni attive: {selected_audit['open_positions_count']})")
            logger.info("=" * 80)
            success = run_single_cycle(selected_ticker)
        else:
            logger.warning("=" * 80)
            logger.warning("ATTENZIONE: Tutti i mercati attivi in questo ciclo hanno raggiunto il cap massimo di posizioni aperte!")
            logger.warning("Salto l'analisi e la propagazione del grafo per questo turno.")
            logger.warning("=" * 80)
            # Incrementiamo comunque il cycle_index per evitare di rimanere bloccati sullo stesso asset al prossimo turno
            cycle_index = (cycle_index + 1) % len(tickers)
        
        # Calcola il prossimo orario di avvio
        next_run = datetime.datetime.now() + datetime.timedelta(minutes=interval_minutes)
        logger.info(f"Prossima analisi programmata per le ore: {next_run.strftime('%H:%M:%S')}")
        
        # Gestisce il tempo trascorso durante il calcolo degli LLM per mantenere la precisione temporale
        elapsed = time.time() - start_time
        sleep_time = max(0, interval_seconds - elapsed)
        
        if sleep_time > 0:
            logger.info(f"In attesa per {round(sleep_time / 60, 1)} minuti...")
            try:
                time.sleep(sleep_time)
            except KeyboardInterrupt:
                logger.info("Rilevato KeyboardInterrupt. Arresto pianificatore in corso...")
                break
        else:
            logger.warning(f"L'elaborazione ha impiegato {round(elapsed / 60, 1)} minuti, superando l'intervallo impostato!")
            logger.info("Avvio immediato del prossimo ciclo.")


if __name__ == "__main__":
    main()
