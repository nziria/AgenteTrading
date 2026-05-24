# Guida di Architettura: Sistema Multi-Agente & Integrazione MetaTrader 5 (MT5)

Benvenuto nella guida tecnica di **TradingAgents**. Questo documento descrive l'architettura del sistema, il ruolo di ciascun agente intelligente basato su modelli LLM locali (Qwen2.5) e l'integrazione real-time con **MetaTrader 5 (MT5)**.

---

## Panoramica Generale

Il sistema **TradingAgents** è un framework autonomo di trading algoritmico che combina:

- **Intelligenza Artificiale locale** via modelli Qwen2.5 (eseguiti su GPU RTX 4060 tramite Ollama)
- **Analisi multi-agente** che simula un comitato d'investimento professionale
- **Esecuzione real-time su MetaTrader 5** per acquisto e vendita diretti sul mercato

Il tutto gira in modo completamente automatico attraverso uno scheduler rotativo che ogni **10 minuti** analizza un asset diverso e, se le condizioni lo permettono, apre o chiude posizioni direttamente su MT5.

---

## 1. Lo Scheduler Rotativo (`run_scheduler.py`)

Lo scheduler è il motore centrale del sistema. Avviato tramite `uv run python run_scheduler.py`, esegue un ciclo infinito con le seguenti fasi:

### Asset a Rotazione (ogni 10 minuti)

Il sistema alterna l'analisi tra quattro ticker principali:

| # | Ticker    | Tipo   | Soglia Profit-Taking |
|---|-----------|--------|----------------------|
| 1 | `BTC-USD` | Cripto | $5.00 USD            |
| 2 | `XAUUSD`  | Oro    | $5.00 USD            |
| 3 | `EURUSD`  | Forex  | $3.00 USD            |
| 4 | `GBPUSD`  | Forex  | $3.00 USD            |

### Fase 1 — Pre-Audit Posizioni (PRIMA dell'analisi LLM)

Prima ancora di avviare i modelli linguistici (che richiedono tempo e VRAM), lo scheduler si connette a MT5 e:

1. **Recupera le posizioni aperte** per il ticker corrente in tempo reale.
2. **Controlla il profitto fluttuante** di ogni posizione:
   - Se supera la soglia di profitto (es. $3.00 per EURUSD), chiude immediatamente la posizione su MT5 e incassa il guadagno.
3. **Controlla il numero di posizioni attive**:
   - Se ci sono già **2 o più posizioni aperte** sullo stesso simbolo, **salta completamente l'analisi LLM** per evitare sovraesposizione. Questo è un blocco programmatico, indipendente dall'AI.

### Fase 2 — Avvio del Grafo Multi-Agente

Solo se il cap non è stato raggiunto, viene avviato il grafo LangGraph con i modelli Qwen2.5.

---

## 2. Il Grafo Multi-Agente (`TradingAgentsGraph`)

Il cuore dell'intelligenza del sistema è un **grafo di stato** implementato in **LangGraph** dove diversi agenti LLM specializzati collaborano come un comitato d'investimento professionale. Ogni agente ha un ruolo preciso e accede a dati reali di mercato.

### Flusso del Grafo

```
Market Analyst
      |
      v
Bull Analyst  +  Bear Analyst
      |                |
      +----+------+----+
           |
           v
    Research Manager (Sintesi)
           |
           v
         Trader
           |
           v
    Risk Analysts (Dibattito)
           |
           v
    Portfolio Manager (Decisione Finale)
           |
           v
    MT5 Executor (Ordine Reale)
```

---

## 3. I Singoli Agenti: Ruolo e Comportamento

### 3.1 Market Analyst

**Ruolo:** Analista tecnico puro. Legge il mercato guardando i dati di prezzo storici.

**Cosa fa:**
- Riceve le candele storiche H1 (orarie) da MT5 per il simbolo corrente.
- Calcola e interpreta gli indicatori tecnici principali:
  - RSI (forza relativa — overbought/oversold)
  - MACD (momentum e inversioni di trend)
  - Bande di Bollinger (volatilità e breakout)
  - EMA10 e SMA200 (trend a breve e lungo termine)
- Identifica livelli chiave di supporto e resistenza.
- Redige un report tecnico oggettivo sullo stato del mercato.

**Dati che riceve da MT5:** Candele OHLCV (Open, High, Low, Close, Volume) in timeframe H1.

---

### 3.2 Bull Analyst (Analista Toro)

**Ruolo:** Avvocato del diavolo rialzista. Costruisce il caso a favore del BUY.

**Cosa fa:**
- Parte dal report del Market Analyst.
- Cerca attivamente segnali bullish: rimbalzi sui supporti, RSI in zona di ipervenduto, breakout positivi, momentum crescente.
- Integra news positive e dati macroeconomici favorevoli.
- Argomenta il motivo per cui il prezzo è destinato a salire.

---

### 3.3 Bear Analyst (Analista Orso)

**Ruolo:** Avvocato del diavolo ribassista. Costruisce il caso a favore del SELL.

**Cosa fa:**
- Parte dagli stessi dati del Market Analyst ma li interpreta in chiave negativa.
- Cerca segnali bearish: resistenze forti, RSI in ipercomprato, divergenze MACD, pressione di vendita.
- Integra rischi macroeconomici e notizie negative.
- Argomenta il motivo per cui il prezzo è destinato a scendere o correggere.

---

### 3.4 Research Manager

**Ruolo:** Sintetizzatore strategico. Bilancia le posizioni toro e orso.

**Cosa fa:**
- Legge entrambi i report del Bull e del Bear Analyst.
- Integra il sentiment dai social media (Reddit, Twitter) dove disponibile.
- Valuta i dati macroeconomici globali (tassi d'interesse, GDP, inflazione).
- Produce un **Investment Plan** equilibrato che definisce:
  - Il bias direzionale principale (bullish/bearish/neutrale)
  - I livelli chiave da monitorare
  - Il contesto di rischio generale

---

### 3.5 Trader Agent (`trader.py`)

**Ruolo:** Traduce il piano in una proposta transattiva concreta con tutti i parametri dell'ordine.

**Cosa fa:**
- Legge l'Investment Plan del Research Manager.
- Controlla il contesto real-time di MT5 (posizioni aperte, saldo, prezzo corrente).
- Propone una delle tre azioni: **Buy**, **Sell** o **Hold**.
- Per ogni Buy o Sell, calcola obbligatoriamente:
  - **Stop Loss (SL):** livello di uscita in perdita per proteggere il capitale.
  - **Take Profit (TP):** livello di uscita in profitto target.
  - **Lot Size:** dimensione della posizione in lotti MT5.

**Regole di Sicurezza Hardcoded nel Prompt:**

| Regola | Dettaglio |
|--------|-----------|
| Stile Scalping | TP e SL molto ravvicinati (0.5x–1x ATR giornaliero) per scalp veloci |
| Lotti standard | Tra 0.01 e 0.05 lotti per operazioni normali |
| Lotto Dinamico | Fino a 0.60 lotti SOLO su BTC-USD con altissima convinzione e TP entro il 2.5% dal prezzo |
| Oro (XAUUSD) | Massimo 0.01–0.03 lotti (cap assoluto 0.05). Mai aggressivo. |
| Esposizione | Se ci sono già posizioni aperte, preferire Hold. Non accumulare posizioni inutili. |

---

### 3.6 Risk Analysts (Dibattito sul Rischio)

**Ruolo:** Comitato di rischio che valuta la proposta del Trader da tre angolazioni diverse.

**Tre sotto-agenti:**
- **Aggressive Risk Analyst:** Valuta se il trade è abbastanza redditizio e se vale la pena il rischio.
- **Conservative Risk Analyst:** Cerca tutti i motivi per cui il trade potrebbe andare male.
- **Neutral Risk Analyst:** Fornisce una visione bilanciata e oggettiva.

I tre si confrontano in un dibattito strutturato (1–2 round configurabili) per affinare la proposta del Trader prima che arrivi al Portfolio Manager.

---

### 3.7 Portfolio Manager (`portfolio_manager.py`)

**Ruolo:** Giudice e decisore finale. Emette il verdetto esecutivo.

**Cosa fa:**
- Legge il dibattito completo dei Risk Analysts.
- Rivede il piano del Research Manager e la proposta del Trader.
- Consulta il contesto real-time di MT5 (posizioni attive, saldo, margine).
- Emette la decisione finale con una delle seguenti ratings:
  - **Buy / Overweight:** Entrare o aggiungere alla posizione.
  - **Hold:** Non fare nulla, mantenere lo status quo.
  - **Underweight / Sell:** Ridurre o uscire dalla posizione.

Se la decisione è Buy/Sell, deve fornire obbligatoriamente SL, TP e Lotto definitivi (non può lasciarli a null).

**Regole di Sicurezza:** Identiche a quelle del Trader, con la direttiva aggiuntiva che se ci sono già posizioni aperte sullo stesso simbolo, deve fortemente preferire Hold per evitare overexposure.

---

## 4. L'Integrazione con MetaTrader 5

### 4.1 Come i Dati MT5 Entrano nel Sistema (`mt5_data.py`)

Ogni volta che un agente viene invocato, riceve nel suo prompt un blocco di contesto live chiamato **METATRADER 5 REAL-TIME ACCOUNT & MARKET CONTEXT** che contiene:

```
### METATRADER 5 REAL-TIME ACCOUNT & MARKET CONTEXT:
[Dati Account: Saldo, Equity, Margine Libero, Leva]
[Posizioni Aperte: Ticket, Tipo, Lotti, P/L corrente, SL/TP impostati]
[Candele H1: Breakdown degli ultimi 50 candles con OHLCV]
```

Questo permette agli agenti di prendere decisioni basate su dati reali e non simulati.

**Tre funzioni principali di estrazione:**

| Funzione | Cosa Estrae |
|----------|-------------|
| `get_mt5_account_info()` | Saldo, equity, margine usato/libero, leva |
| `get_mt5_open_positions(symbol)` | Posizioni aperte: ticket, tipo BUY/SELL, lotti, prezzo ingresso, P/L corrente, SL, TP |
| `get_mt5_candlestick_breakdown(symbol, H1)` | Ultime 50 candele orarie con OHLCV e breakdown dei principali indicatori |

---

### 4.2 Come Vengono Eseguiti gli Ordini (`mt5_executor.py`)

Dopo che il Portfolio Manager emette il suo verdetto, se `MT5_AUTO_TRADE_ENABLED=true` nel file `.env`, il sistema compila ed esegue un ordine reale su MT5.

**Parametri dell'ordine:**
```python
request = {
    "action":       mt5.TRADE_ACTION_DEAL,            # Ordine a mercato immediato
    "symbol":       "BTCUSD",                          # Simbolo normalizzato
    "volume":       0.03,                              # Lotti calcolati dall'agente
    "type":         mt5.ORDER_TYPE_BUY,               # Direzione (BUY o SELL)
    "price":        mt5.symbol_info_tick(symbol).ask, # Prezzo corrente di mercato
    "sl":           76826.95,                          # Stop Loss calcolato
    "tp":           78350.44,                          # Take Profit calcolato
    "comment":      "TradingAgents_PM",               # Identificativo del sistema
    "type_filling": mt5.ORDER_FILLING_FOK,            # Tipo riempimento Fast or Kill
}
result = mt5.order_send(request)
```

**Sistema Multi-Filling Cascade:** Se il broker rifiuta il tipo di riempimento standard (FOK), il sistema tenta automaticamente con IOC, poi con RETURN, garantendo che l'ordine venga sempre eseguito senza interruzioni.

---

### 4.3 Come Vengono Chiuse le Posizioni (`close_mt5_position`)

La chiusura avviene tramite ordine opposto referenziato al ticket originale:

- Per chiudere un **BUY** aperto → invia un ordine di **SELL** dello stesso volume.
- Per chiudere un **SELL** aperto → invia un ordine di **BUY** dello stesso volume.

Il sistema usa `position=ticket` per linkare esattamente l'ordine di chiusura alla posizione originale.

---

## 5. Configurazione del Sistema (`.env`)

Tutti i parametri chiave sono configurabili tramite il file `.env` nella root del progetto:

```ini
# Modelli LLM (Ollama locale)
TRADINGAGENTS_QUICK_THINK_LLM=qwen2.5:3b    # Agenti veloci (Market Analyst, Bull, Bear)
TRADINGAGENTS_DEEP_THINK_LLM=qwen2.5:7b     # Agenti profondi (Research Mgr, Portfolio Mgr)

# Connessione MetaTrader 5
MT5_ACCOUNT_ID=840269
MT5_SERVER=UltimaMarkets-Demo
MT5_AUTO_TRADE_ENABLED=true                  # Abilita ordini reali su MT5

# Parametri di sicurezza ordini
MT5_SAFETY_SL_PCT=0.015                      # SL fallback: 1.5% dal prezzo di ingresso
MT5_SAFETY_TP_PCT=0.030                      # TP fallback: 3.0% dal prezzo di ingresso

# Strategia Multi-Asset
TRADINGAGENTS_TICKERS=BTC-USD,XAUUSD,EURUSD,GBPUSD
MT5_PROFIT_TAKING_THRESHOLD=5.00             # Soglia profit-taking per BTC e Oro
MT5_MAX_OPEN_POSITIONS=2                     # Cap max posizioni per simbolo
```

---

## 6. Meccanismi di Protezione del Capitale

| Rischio | Protezione | Dove è Implementato |
|---------|------------|---------------------|
| Sovraesposizione per simbolo | Cap di max 2 posizioni. Se superato, stop all'analisi. | `run_scheduler.py` (programmatico) |
| Volatilità Oro | Lotto fisso 0.01–0.03, max 0.05. Scalp strettissimi. | Prompt Trader + Portfolio Manager |
| Perdite da trend contrari | SL obbligatorio su ogni ordine. Default 1.5%. | MT5 Executor + Prompt Agenti |
| Guadagni che evaporano | TP automatico quando profitto supera la soglia ($3/$5). | `run_scheduler.py` (pre-audit) |
| Lotti eccessivi | Lotto standard 0.01–0.05. Dinamico solo BTC con TP ravvicinato. | Prompt Trader + Portfolio Manager |
| Cicli inutili su asset bloccati | Skip del grafo se il cap è già raggiunto. | `run_scheduler.py` (programmatico) |
