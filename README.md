# AI Smart Grid Trading System

A modular, safety-first algorithmic trading platform for **Bitget Spot only**.

## Non-negotiable safety boundaries

- Spot trading only. No futures, margin, leverage, or short selling.
- No withdrawal permission or withdrawal functionality.
- Paper trading is the initial operating mode.
- Live trading must require an explicit user enablement; deployment never enables it automatically.
- No automatic liquidation of inventory. Selling holdings solely to rebalance requires explicit authorization.
- The LLM is advisory only. All trading decisions pass through deterministic strategy, risk, and execution services.
- Exchange credentials must be encrypted at rest and must never be logged or sent to an LLM.

## Planned architecture

- Python backend and API
- PostgreSQL persistence and migrations
- Bitget Spot connector
- Quantitative strategy and grid management
- Portfolio allocation and risk controls
- Telegram control interface
- Web dashboard
- Background workers and recovery/reconciliation

## Delivery approach

Implementation is incremental. Each phase must include tests and a status update in `PROJECT_STATUS.md`. No feature is considered complete until it has been implemented and tested.

## Current status

Repository bootstrap only. Trading functionality is not implemented and this repository does not place orders.
