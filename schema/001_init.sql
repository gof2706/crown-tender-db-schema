-- Схема БД «Тендерная площадка» (система мониторинга госзакупок)
--
-- Модель:
--   companies   — все организации в системе (и заказчики, и участники торгов)
--   tenders     — тендер, публикует компания-заказчик
--   lots        — тендер может состоять из нескольких лотов (отдельных предметов закупки)
--   bids        — ставки компаний по конкретному лоту
--   contractors — компания, ставшая исполнителем по выигранному лоту (с реквизитами контракта)
--
-- contractors вынесена отдельной таблицей, а не флагом на bids, потому что у исполнителя
-- появляются атрибуты, не нужные на этапе торгов (номер контракта, дата подписания,
-- итоговая сумма контракта может отличаться от суммы ставки после согласования).

CREATE TABLE IF NOT EXISTS companies (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    inn         VARCHAR(12) NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tenders (
    id                  BIGSERIAL PRIMARY KEY,
    title               TEXT NOT NULL,
    customer_company_id BIGINT NOT NULL REFERENCES companies(id) ON DELETE RESTRICT,
    budget              NUMERIC(14, 2) NOT NULL CHECK (budget >= 0),
    status              TEXT NOT NULL DEFAULT 'draft'
                            CHECK (status IN ('draft', 'active', 'closed', 'cancelled')),
    published_at        TIMESTAMPTZ,
    deadline_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS lots (
    id              BIGSERIAL PRIMARY KEY,
    tender_id       BIGINT NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL,
    starting_price  NUMERIC(14, 2) NOT NULL CHECK (starting_price >= 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS bids (
    id              BIGSERIAL PRIMARY KEY,
    lot_id          BIGINT NOT NULL REFERENCES lots(id) ON DELETE CASCADE,
    company_id      BIGINT NOT NULL REFERENCES companies(id) ON DELETE RESTRICT,
    amount          NUMERIC(14, 2) NOT NULL CHECK (amount >= 0),
    submitted_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lot_id, company_id, submitted_at)
);

CREATE TABLE IF NOT EXISTS contractors (
    id                  BIGSERIAL PRIMARY KEY,
    lot_id              BIGINT NOT NULL UNIQUE REFERENCES lots(id) ON DELETE CASCADE,
    company_id          BIGINT NOT NULL REFERENCES companies(id) ON DELETE RESTRICT,
    winning_bid_id      BIGINT NOT NULL REFERENCES bids(id) ON DELETE RESTRICT,
    contract_number     TEXT NOT NULL,
    contract_amount     NUMERIC(14, 2) NOT NULL CHECK (contract_amount >= 0),
    contract_signed_at  DATE NOT NULL
);

-- Индексы под предсказуемые паттерны выборки

-- фильтрация тендеров по заказчику и статусу — частый запрос в личном кабинете заказчика
CREATE INDEX IF NOT EXISTS idx_tenders_customer_company_id ON tenders (customer_company_id);
CREATE INDEX IF NOT EXISTS idx_tenders_status ON tenders (status);

-- лоты конкретного тендера — почти всегда выбираются вместе
CREATE INDEX IF NOT EXISTS idx_lots_tender_id ON lots (tender_id);

-- все ставки по лоту (для определения победителя) и все ставки компании (история участия)
CREATE INDEX IF NOT EXISTS idx_bids_lot_id ON bids (lot_id);
CREATE INDEX IF NOT EXISTS idx_bids_company_id ON bids (company_id);

-- аналитика по исполнителям: "топ компаний по сумме контрактов за период"
CREATE INDEX IF NOT EXISTS idx_contractors_company_id ON contractors (company_id);
CREATE INDEX IF NOT EXISTS idx_contractors_signed_at ON contractors (contract_signed_at);
