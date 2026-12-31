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

This repository contains a working paper-trading prototype with grid planning, a paper exchange, rule-based market analysis, portfolio grouping, risk controls, Telegram controls, a dashboard, PostgreSQL migrations, and automated tests.

The latest independently inspected GitHub Actions run for commit `3f4bb8a5b25f16bd1279357f77899320d3e3ff32` completed with **39 tests passed** using Python 3.12 and PostgreSQL 16. This does not establish authenticated Bitget/Telegram integration or production readiness.

**Release status: paper trading and controlled testing only. Live trading is not approved.** The current analysis is deterministic indicator/rule logic, not machine learning. See `PROJECT_STATUS.md` and `AUDIT_REPORT.md` for verified status, gaps, and release gates.
