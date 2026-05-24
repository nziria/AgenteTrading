# 🚀 Roadmap: Integrazione MetaTrader 5 (MT5) in TradingAgents

Questo documento definisce il piano d'azione dettagliato per trasformare il framework di ricerca **TradingAgents** in un sistema di **trading semi-automatico o automatico** collegato direttamente al tuo terminale **MetaTrader 5 (MT5)** locale. 

Grazie a questa integrazione, gli agenti locali (alimentati da **Ollama con Qwen 2.5**) potranno:
1. Leggere i dati di mercato reali, lo spread e la volatilità (ATR) direttamente da MT5.
2. Monitorare il saldo del tuo conto, il margine e la leva per calcolare il *Lot Size* ottimale (Risk Management).
3. Rilevare posizioni già aperte per evitare sovraesposizioni dello stesso asset.
4. Generare verdetti di trading completi di **Stop Loss (SL)** e **Take Profit (TP)** dinamici.
5. Inviare automaticamente gli ordini a mercato su MT5.

---

## 📐 Architettura del Flusso Operativo

Il seguente diagramma mostra come i nuovi moduli MT5 si interfacceranno con il grafo multi-agente esistente:

```mermaid
graph TD
    %% Agenti e Grafi %%
    CLI[CLI / main.py] -->|Avvia Analisi| Graph[Grafo Multi-Agente]
    
    subgraph LangGraph [Grafo Multi-Agente - LangGraph]
        MA[Market Analyst]
        RM[Risk Manager]
        PM[Portfolio Manager / Trader]
    end
    
    %% Flusso Dati e Connessione MT5 %%
    MT5_Bridge[MT5 Bridge / mt5_client.py] <-->|Connessione Nativa Windows| MT5_App[Terminale MetaTrader 5]
    
    %% Nuovi Tool %%
    MT5_Bridge -->|Fornisce Dati Live| Tool_Price[Tool: get_mt5_live_price]
    MT5_Bridge -->|Fornisce Info Conto| Tool_Account[Tool: get_mt5_account_info]
    MT5_Bridge -->|Fornisce Posizioni| Tool_Positions[Tool: get_mt5_open_positions]
    
    %% Nuovi Tool Registrati in core_stock_tools.py %%
    Tool_Breakdown[Tool: get_mt5_candlestick_breakdown]
    
    %% Collegamento Tool -> Agenti %%
    Tool_Price -.->|Prezzo Bid/Ask & Spread| MA
    Tool_Breakdown -.->|Zone Supporto/Resistenza & Candlestick patterns| MA
    Tool_Account -.->|Saldo reale & Margine| RM
    Tool_Positions -.->|Verifica esposizione attuale| RM
    
    %% Decisione & Esecuzione %%
    MA -->|Analisi Tecnica| PM
    RM -->|Dimensionamento Lotti| PM
    PM -->|Genera Segnale Strutturato JSON: BUY/SELL + SL/TP + Lotti| Executor[MT5 Order Executor]
    
    Executor -->|Invia mt5.order_send| MT5_Bridge
```

---

## 📋 Lista delle Attività (TODO List)

### 🟩 Fase 1: Setup dell'Ambiente e Connessione Base
Obiettivo: installare i requisiti e connettere Python a MT5 su Windows.

- [x] **1.1. Installare la libreria MetaTrader5**
  La libreria ufficiale funziona nativamente su Windows. Aggiunta alle dipendenze del progetto (`uv add MetaTrader5`).
- [x] **1.2. Configurare le credenziali nel file `.env`**
  Aggiunte le chiavi `MT5_ACCOUNT_ID`, `MT5_PASSWORD`, `MT5_SERVER` e `MT5_PATH` con supporto a login diretto o fallback al terminale aperto.
- [x] **1.3. Creare il client di connessione `mt5_client.py`**
  Sviluppato `tradingagents/dataflows/mt5_client.py` con pool di connessione automatico e login automatico pulito.

---

### 🟨 Fase 2: Creazione dei Tool per gli Agenti LLM (MT5 come Unica Fonte di Verità)
Obiettivo: esporre i dati storici, live, metriche tecniche e breakdown di MT5 come strumenti utilizzabili da Ollama.

- [x] **2.1. Tool Dati Storici e Prezzi Live: `get_mt5_market_data(symbol, timeframe, count)`**
  * Converte il timeframe desiderato e recupera OHLCV direttamente da MT5.
  * Estrae i tick Bid, Ask e lo **Spread effettivo** in tempo reale.
- [x] **2.2. Tool Analisi Tecnica e Volatilità: `get_mt5_technical_indicators(symbol, timeframe)`**
  * Calcola tutti gli indicatori tecnici (ATR per volatilità, RSI, MACD, Moving Averages) direttamente da candele MT5.
- [x] **2.3. Tool Breakdown Candele e Price Action: `get_mt5_candlestick_breakdown(symbol, timeframe)`**
  * Rileva supporti/resistenze, corpi candele, spreads e pattern di price action (Hammer, Pinbar, Engulfing, Doji) su MT5 live.
- [x] **2.4. Tool Gestione Rischio: `get_mt5_account_info()`**
  * Interroga MT5 per ottenere Balance, Equity, Margin, Free Margin e Leverage reale.
- [x] **2.5. Tool Esposizione Attuale: `get_mt5_open_positions(symbol)`**
  * Rileva lotti a mercato e profitti correnti per prevenire duplicazione di posizioni.

---

### 🟧 Fase 3: Upgrade dei Prompt dei Modelli (Ollama / Qwen)
Obiettivo: istruire gli agenti a consumare i nuovi dati e breakdown di MT5 per formulare SL/TP e lotti.

- [x] **3.1. Istruire il Market Analyst (Analisi basata su MT5)**
  * Registrato il tool `get_mt5_candlestick_breakdown` nel workflow di LangGraph e integrato nel nodo del `Market Analyst`.
  * Istruito a richiedere sempre il breakdown di price action e lo spread in tempo reale prima di compilare il report tecnico.
- [x] **3.2. Istruire il Risk Manager**
  * Creato l'iniettore centralizzato `get_mt5_context()` che recupera saldo, posizioni aperte e analisi in tempo reale dal terminale.
  * Modificati i prompt dei 3 debater del Risk Management (Aggressive, Conservative, Neutral Analysts) per consumare queste informazioni e valutare i lotti ideali.
- [x] **3.3. Istruire il Portfolio Manager (Trader)**
  * Aggiornati i prompt del Trader e del Portfolio Manager per incorporare i limiti reali di margine e proporre verdetti completi di `lot_size`, `stop_loss` e `take_profit` precisi e sicuri in formato JSON.

---

### 🟥 Fase 4: Sviluppo del Modulo di Esecuzione Ordini (Bridge)
Obiettivo: tradurre la decisione degli agenti in un ordine reale su MT5.

- [x] **4.1. Sviluppare `mt5_executor.py`**
  * Creato `tradingagents/dataflows/mt5_executor.py` con protezione broker multi-filling (IOC, FOK e standard return) per evitare transazioni fallite.
  * Inserito un validatore dinamico dei livelli minimi consentiti (*stoplevel* del broker) che corregge automaticamente TP e SL per prevenire il famoso errore MT5 `Invalid stops` (retcode 10016).
- [x] **4.2. Gestione degli Errori e Notifiche**
  * Hooked il bridge direttamente nel ciclo finale di esecuzione di LangGraph (`TradingAgentsGraph._run_graph`).
  * Aggiunto il controllo centralizzato tramite flag `.env` (`MT5_AUTO_TRADE_ENABLED`) e persistenza del ticket ID nel log.

---

## ⚠️ Avvertenze di Sicurezza

> [!CAUTION]
> 1. **Usa sempre un Conto Demo (Paper Trading) all'inizio!** Prima di far girare un agente LLM locale con soldi veri su MT5, testa l'integrazione per almeno 2-3 settimane in modalità Demo per assicurarti che il calcolo dei lotti e dei TP/SL avvenga senza errori di virgole decimali.
> [!WARNING]
> 2. **Gestione del tempo di elaborazione:** I modelli locali su RTX 4060 impiegano circa 2-3 minuti per completare il dibattito degli agenti. Per questo motivo, questa integrazione è ideale per il trading su grafici a **Timeframe medio/alti (H1, H4, Daily)** e non per lo scalping veloce al secondo (M1), dove il prezzo potrebbe muoversi troppo velocemente durante il ragionamento dell'LLM.
