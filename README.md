# AgenteTrading 📈

[![GitHub license](https://img.shields.io/github/license/nziria/AgenteTrading?style=flat-square&color=blue)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/nziria/AgenteTrading?style=flat-square)](https://github.com/nziria/AgenteTrading/stargazers)
[![Local LLM](https://img.shields.io/badge/LLM-Local%20(Ollama%20%2B%20Qwen2.5)-orange?style=flat-square)](#)
[![MT5 Integration](https://img.shields.io/badge/MetaTrader-5--Integration-brightgreen?style=flat-square)](#)

Questo repository è un **fork personalizzato** del framework open-source **[TradingAgents](https://github.com/TauricResearch/TradingAgents)** (sviluppato originariamente dal team di **[Tauric Research](https://tauric.ai/)**, non da me).

Su questa base solida, **nziria** ha implementato estensioni proprietarie e adattamenti specifici per connettere l'analisi finanziaria multi-agente direttamente a **MetaTrader 5 (MT5)**, eseguendo il sistema interamente in **locale** tramite modelli LLM leggeri e performanti.

---

## 🚀 Caratteristiche Esclusive di questa Build

Rispetto al framework originario, questa versione introduce logiche avanzate e integrazioni dirette per il trading reale o in modalità demo:

1. **Local-First LLM Architecture**: 
   * Sfrutta **Ollama** in locale per eseguire l'intera pipeline di ragionamento degli agenti.
   * Modello rapido: `qwen2.5:3b` per compiti veloci.
   * Modello di profondità: `qwen2.5:7b` per dibattiti e analisi complesse.
2. **Integrazione MetaTrader 5 (MT5)**:
   * Esecuzione e gestione automatica degli ordini reali (o demo) direttamente su MT5 per Forex (`EURUSD`, `GBPUSD`), Cripto (`BTC-USD`) e Metalli (`XAUUSD`).
3. **Gestione Intelligente dei Weekend**:
   * Blocco automatico dei mercati tradizionali (Forex e Metalli) durante il fine settimana (dalle 20:00 del venerdì fino a domenica notte).
   * Durante la chiusura dei mercati tradizionali, l'agente focalizza il trading esclusivamente sulle criptovalute (`BTC-USD`).
4. **Take Profit (TP) Scalato & Trailing Stop Forex**:
   * Implementazione di logiche di uscita avanzate per il Forex:
     * **TP dinamico** proporzionale alla dimensione del lotto per massimizzare i profitti fluttuanti.
     * **Trailing Stop persistente** salvato su file di memoria (`trailing_profits.json`) che segue il prezzo a favore e chiude la posizione in caso di pullback.
5. **Scheduler & Trailing Monitor Dedicati**:
   * Script pronti all'uso per mantenere il bot in esecuzione continua su Windows o Linux tramite `uv`.

---

## 🛠️ Architettura Multi-Agente del Sistema

La logica di analisi si basa su un'organizzazione a comparti (proprio come una vera società di investimento):

* **Team Analisti**: 
  * *Fundamentals Analyst* (analisi dati societari e fondamentali).
  * *Technical Analyst* (calcolo e interpretazione di pattern grafici, MACD, RSI, ecc.).
  * *Sentiment Analyst* (monitoraggio del mercato e trend su notizie recenti).
* **Team Ricercatori (Debate)**:
  * Ricercatori rialzisti (Bullish) e ribassisti (Bearish) si confrontano in dibattiti multi-turno per valutare rischi e benefici degli asset correnti.
* **Trader Agent**:
  * Raccoglie i report e prende la decisione finale di acquisto, vendita o attesa.
* **Risk Management & Portfolio Manager**:
  * Il Risk Manager valuta l'esposizione massima e la volatilità, mentre il Portfolio Manager valida ed esegue l'operazione interfacciandosi con MT5.

---

## 📦 Installazione e Configurazione

### Prerequisiti
* Python 3.13+
* [Ollama](https://ollama.com/) installato in locale.
* **MetaTrader 5** (attivo e loggato a un conto Demo/Reale se si desidera l'auto-trading).

### Configurazione LLM (Ollama)
Scarica i modelli Qwen locali necessari:
```bash
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
```

### Setup del Progetto
Utilizza `uv` (consigliato per la massima velocità di installazione) o `pip`:

1. Clona il repository:
   ```bash
   git clone https://github.com/nziria/AgenteTrading.git
   cd AgenteTrading
   ```
2. Crea ed installa le dipendenze:
   ```bash
   uv venv
   uv pip install .
   ```
3. Configura le variabili d'ambiente creando un file `.env` a partire dall'esempio:
   ```bash
   cp .env.example .env
   ```
   *Nel file `.env`, assicurati di configurare correttamente i parametri di MT5 e i modelli Ollama.*

---

## 🚦 Come Avviare l'Agente

Questa personalizzazione include due script principali ottimizzati per essere eseguiti come daemon in background:

### 1. Pianificatore di Analisi (`run_scheduler.py`)
Esegue a rotazione (ogni 10 minuti di default) l'analisi sugli asset configurati (`BTC-USD`, `XAUUSD`, `EURUSD`, `GBPUSD`). Se il mercato è aperto e non è stato raggiunto il cap massimo di posizioni, invia i comandi di trading a MT5.
```bash
uv run python run_scheduler.py
```

### 2. Monitor del Trailing Stop (`run_trailing_monitor.py`)
Un modulo in tempo reale che monitora costantemente le posizioni Forex attive su MT5. Calcola il TP scalato e il Trailing Stop in base al volume aperto, aggiornando lo stato in tempo reale.
```bash
uv run python run_trailing_monitor.py
```

---

## 💾 Persistenza e Memoria Storica
Il sistema persiste la memoria decisionale in `~/.tradingagents/memory/trading_memory.md`. 
Ad ogni ciclo, l'agente apprende dai trade passati analizzando il rendimento (inclusa l'Alpha rispetto all'S&P 500) per affinare le decisioni future (apprendimento continuo tramite riflessione).

---

## 🛡️ Disclaimer
*Questo software è fornito a scopo educativo e di ricerca. Il trading su mercati finanziari reali comporta rischi elevati. Gli automatismi forniti da modelli LLM possono comportarsi in modo inaspettato. Gli autori non si assumono alcuna responsabilità per perdite finanziarie derivanti dall'utilizzo di questo bot.*

---

## 🤝 Riconoscimenti e Crediti

Questo progetto è un fork e un'estensione personalizzata del framework open-source **[TradingAgents](https://github.com/TauricResearch/TradingAgents)** sviluppato da **[Tauric Research](https://tauric.ai/)**. Si ringraziano gli sviluppatori originari per lo straordinario lavoro di ricerca e sviluppo nel campo del trading multi-agente basato su LLM.

Se utilizzi questo framework o questa estensione per scopi scientifici, ti invitiamo a citare il lavoro originale:

```bibtex
@misc{xiao2025tradingagentsmultiagentsllmfinancial,
      title={TradingAgents: Multi-Agents LLM Financial Trading Framework}, 
      author={Yijia Xiao and Edward Sun and Di Luo and Wei Wang},
      year={2025},
      eprint={2412.20138},
      archivePrefix={arXiv},
      primaryClass={q-fin.TR},
      url={https://arxiv.org/abs/2412.20138}, 
}
```

---
*Personalizzazione e adattamenti a cura di [nziria](https://github.com/nziria).*
