import os
import logging
import MetaTrader5 as mt5
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Assicuriamoci che le variabili d'ambiente di .env vengano caricate
load_dotenv()

def initialize_mt5() -> bool:
    """
    Inizializza la connessione nativa con il terminale MetaTrader 5 locale.
    Se configurati nel file .env, esegue anche il login automatico al conto.
    """
    logger.info("Inizializzazione della connessione con MetaTrader 5...")
    
    # Caricamento delle configurazioni dal file .env
    account_id_str = os.getenv("MT5_ACCOUNT_ID")
    password = os.getenv("MT5_PASSWORD")
    server = os.getenv("MT5_SERVER")
    terminal_path = os.getenv("MT5_PATH")

    # Controlli sul percorso dell'eseguibile terminal64.exe di MT5
    init_kwargs = {}
    if terminal_path:
        path_obj = Path(terminal_path)
        if not path_obj.exists():
            logger.warning(f"Il percorso specificato per MT5_PATH '{terminal_path}' non esiste. Tentativo di avvio automatico standard.")
        else:
            logger.info(f"Avvio di MT5 dal percorso: {terminal_path}")
            init_kwargs["path"] = terminal_path

    # Tentativo di inizializzazione base del terminale
    if not mt5.initialize(**init_kwargs):
        logger.error(f"Errore di inizializzazione base di MT5: {mt5.last_error()}")
        return False

    # Se l'utente ha fornito un ID account in .env, tentiamo il login automatico
    if account_id_str:
        try:
            account_id = int(account_id_str)
        except ValueError:
            logger.error(f"Errore: MT5_ACCOUNT_ID '{account_id_str}' non è un numero valido.")
            mt5.shutdown()
            return False

        logger.info(f"Tentativo di login all'account MT5 #{account_id} sul server '{server}'...")
        
        # Esecuzione del login
        login_success = mt5.login(
            login=account_id,
            password=password if password else "",
            server=server if server else ""
        )

        if not login_success:
            logger.error(f"Login MT5 fallito. Codice errore: {mt5.last_error()}")
            mt5.shutdown()
            return False
            
        logger.info("Login MT5 effettuato con successo!")
    else:
        logger.info("Nessun account specificato in MT5_ACCOUNT_ID. Utilizzato il profilo attivo correntemente nel terminale MT5.")

    # Recupero delle informazioni sul conto per confermare la connessione
    account_info = mt5.account_info()
    if account_info is not None:
        logger.info(f"Connesso correttamente!")
        logger.info(f" - Broker: {account_info.company}")
        logger.info(f" - Account: #{account_info.login} ({account_info.name})")
        logger.info(f" - Saldo: {account_info.balance} {account_info.currency}")
        logger.info(f" - Leva: 1:{account_info.leverage}")
    else:
        logger.warning("Connessione stabilita, ma impossibile recuperare le informazioni del conto.")

    return True

def shutdown_mt5():
    """
    Termina la sessione e disconnette Python da MetaTrader 5 in modo pulito.
    """
    logger.info("Chiusura della sessione MetaTrader 5 in corso...")
    mt5.shutdown()
    logger.info("Connessione MT5 chiusa con successo.")

if __name__ == "__main__":
    # Test di connessione stand-alone
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    print("=== TEST DI CONNESSIONE METATRADER 5 ===")
    if initialize_mt5():
        print("\n[SUCCESS] Connessione a MT5 riuscita!")
        shutdown_mt5()
    else:
        print("\n[FAILED] Impossibile connettersi a MT5.")
