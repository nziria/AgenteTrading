import os
import sys
import time
import logging
from dotenv import load_dotenv

# Configura logger per il monitor
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("TrailingMonitor")

# Importiamo la funzione di audit esistente per non duplicare la logica
from run_scheduler import audit_and_manage_positions

def main():
    load_dotenv()
    
    tickers_env = os.getenv("TRADINGAGENTS_TICKERS")
    if tickers_env:
        tickers = [t.strip() for t in tickers_env.split(",") if t.strip()]
    else:
        tickers = ["BTC-USD", "XAUUSD", "EURUSD", "GBPUSD"]
        
    print("┌────────────────────────────────────────────────────────┐")
    print("│     TRADINGAGENTS - MONITOR TRAILING STOP REAL-TIME    │")
    print("│                                                        │")
    print("│  • Frequenza di esecuzione: Ogni 1 secondo             │")
    print(f"│  • Ticker monitorati: {', '.join(tickers):<31}│")
    print("│                                                        │")
    print("│  NOTA: Questo script gira in background e chiude le    │")
    print("│  posizioni istantaneamente al tocco del Trailing Stop  │")
    print("│  o del Take Profit.                                    │")
    print("└────────────────────────────────────────────────────────┘")

    # Manteniamo traccia del numero di posizioni aperte per evitare log continui inutili
    last_positions_count = {ticker: -1 for ticker in tickers}

    while True:
        try:
            for ticker in tickers:
                # Modifichiamo temporaneamente il livello di log globale per evitare
                # che la funzione audit spammi la console ogni secondo se non ci sono novità
                # (L'implementazione attuale logga molto, ma il logger root potrebbe intercettarli)
                
                audit_res = audit_and_manage_positions(ticker)
                
                current_count = audit_res.get("open_positions_count", 0)
                
                # Log solo se cambia il numero di posizioni o per segnali vitali
                # NOTA: audit_and_manage_positions stampa comunque i propri log tramite logger root, 
                # il che è voluto per tracciare i cambiamenti del trailing.
                if current_count != last_positions_count[ticker]:
                    logger.info(f"[{ticker}] Posizioni aperte aggiornate: {current_count}")
                    last_positions_count[ticker] = current_count
                    
            time.sleep(1)
            
        except KeyboardInterrupt:
            logger.info("Rilevato arresto (KeyboardInterrupt). Monitor Trailing Stop terminato.")
            break
        except Exception as e:
            logger.error(f"Errore durante il ciclo di monitoraggio: {e}")
            time.sleep(5) # Pausa più lunga in caso di errore per evitare loop frenetici

if __name__ == "__main__":
    main()
